// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmEconomic {
    function createSelectFork(string calldata urlOrAlias, uint256 blockNumber) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
    function etch(address target, bytes calldata code) external;
}

interface IOracleEconomic {
    function price() external view returns (uint256);
    function BASE_FEED_1() external view returns (address);
}

interface IAggregatorEconomic {
    function latestRoundData()
        external
        view
        returns (uint80, int256, uint256, uint256, uint80);
}

/// @dev Runtime-embedded immutable values survive vm.etch; no live feed is modified.
contract SyntheticEconomicFeed {
    int256 public immutable answer;
    uint256 public immutable updatedAt;

    constructor(int256 answer_, uint256 updatedAt_) {
        answer = answer_;
        updatedAt = updatedAt_;
    }

    function decimals() external pure returns (uint8) { return 8; }

    function latestRoundData()
        external
        view
        returns (uint80 roundId, int256 answer_, uint256 startedAt, uint256 updatedAt_, uint80 answeredInRound)
    {
        return (8, answer, 1, updatedAt, 8);
    }
}

/// @notice Tests price propagation and Morpho Blue health-factor sensitivity on a pinned fork.
/// @dev Health-factor calculations mirror Morpho Blue's _isHealthy formula. No protocol state
///      mutation, borrower action, token transfer, borrow, or liquidation is performed.
contract SUSDSOracleEconomicSensitivityForkTest {
    VmEconomic private constant vm =
        VmEconomic(address(uint160(uint256(keccak256("hevm cheat code")))));

    uint256 private constant SNAPSHOT_BLOCK = 26_721_345;
    uint256 private constant ORACLE_PRICE_SCALE = 1e36;
    uint256 private constant WAD = 1e18;
    uint256 private constant LLTV = 965e15; // 96.5%

    address private constant ORACLE = 0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C;
    address private constant BASE_FEED = 0xfF30586cD0F29eD462364C7e81375FC0C71219b1;

    IOracleEconomic private oracle;
    uint256 private baselinePrice;
    int256 private baselineAnswer;

    function setUp() public {
        vm.createSelectFork(vm.envString("RPC_URL"), SNAPSHOT_BLOCK);
        oracle = IOracleEconomic(ORACLE);
        require(oracle.BASE_FEED_1() == BASE_FEED, "unexpected base feed");

        (, int256 answer,, uint256 updatedAt,) =
            IAggregatorEconomic(BASE_FEED).latestRoundData();
        require(answer > 0 && updatedAt > 0, "invalid baseline feed");
        baselineAnswer = answer;
        baselinePrice = oracle.price();
        require(baselinePrice > 0, "zero baseline oracle price");
    }

    function testStalePositiveTwoPercentDropCanFlipNearThresholdHealthModel() public {
        // A 2% lower positive answer with an extremely stale timestamp.
        int256 shockedAnswer = baselineAnswer * 98 / 100;
        SyntheticEconomicFeed synthetic = new SyntheticEconomicFeed(shockedAnswer, 1);
        vm.etch(BASE_FEED, address(synthetic).code);

        uint256 shockedPrice = oracle.price();
        require(shockedPrice < baselinePrice, "oracle did not propagate lower feed answer");
        require(
            shockedPrice * 100 / baselinePrice >= 97 &&
            shockedPrice * 100 / baselinePrice <= 98,
            "unexpected oracle price sensitivity"
        );

        // Hypothetical position only: 100 sUSDS collateral and debt at 99% of
        // the baseline LLTV borrowing capacity. Amounts are in token base units.
        uint256 collateral = 100e18;
        uint256 baselineMaxBorrow = _maxBorrow(collateral, baselinePrice);
        uint256 debt = baselineMaxBorrow * 99 / 100;

        uint256 baselineHealthFactor = baselineMaxBorrow * WAD / debt;
        uint256 shockedMaxBorrow = _maxBorrow(collateral, shockedPrice);
        uint256 shockedHealthFactor = shockedMaxBorrow * WAD / debt;

        require(baselineHealthFactor >= WAD, "model position should start healthy");
        require(shockedHealthFactor < WAD, "2% price drop did not cross modeled LLTV");
    }

    function testStalePositiveTwoPercentRiseIncreasesModeledBorrowCapacity() public {
        int256 higherAnswer = baselineAnswer * 102 / 100;
        SyntheticEconomicFeed synthetic = new SyntheticEconomicFeed(higherAnswer, 1);
        vm.etch(BASE_FEED, address(synthetic).code);

        uint256 higherPrice = oracle.price();
        uint256 baselineCapacity = _maxBorrow(100e18, baselinePrice);
        uint256 higherCapacity = _maxBorrow(100e18, higherPrice);

        require(higherPrice > baselinePrice, "oracle did not propagate higher feed answer");
        require(higherCapacity > baselineCapacity, "modeled capacity did not increase");
    }

    function _maxBorrow(uint256 collateral, uint256 price) private pure returns (uint256) {
        uint256 collateralValueInLoanToken = collateral * price / ORACLE_PRICE_SCALE;
        return collateralValueInLoanToken * LLTV / WAD;
    }
}
