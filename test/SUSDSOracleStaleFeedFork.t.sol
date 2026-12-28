// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface Vm {
    function createSelectFork(string calldata urlOrAlias, uint256 blockNumber) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
    function etch(address target, bytes calldata code) external;
    function expectRevert() external;
}

interface IMorphoOracle {
    function price() external view returns (uint256);
    function BASE_FEED_1() external view returns (address);
}

/// @dev Deliberately stale synthetic Chainlink-compatible feed.
/// All state changes are confined to the Foundry fork through vm.etch.
contract StaleSyntheticFeed {
    function decimals() external pure returns (uint8) { return 8; }

    function latestRoundData()
        external
        pure
        returns (uint80 roundId, int256 answer, uint256 startedAt, uint256 updatedAt, uint80 answeredInRound)
    {
        return (7, 99_989_496, 1, 1, 6);
    }
}

contract NegativeSyntheticFeed {
    function decimals() external pure returns (uint8) { return 8; }

    function latestRoundData()
        external
        pure
        returns (uint80 roundId, int256 answer, uint256 startedAt, uint256 updatedAt, uint80 answeredInRound)
    {
        return (7, -1, 1, 1, 7);
    }
}

/// CI retry marker: compile this probe in an isolated Foundry root.
// @notice First isolated fork probe for Morpho Blue sUSDS/USDT.
/// @dev It only calls the oracle's view method. No Morpho supply, borrow,
/// liquidation, token transfer, or live-chain transaction is performed.
contract SUSDSOracleStaleFeedForkTest {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    uint256 private constant SNAPSHOT_BLOCK = 26_721_345;
    address private constant ORACLE = 0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C;
    address private constant BASE_FEED = 0xfF30586cD0F29eD462364C7e81375FC0C71219b1;

    IMorphoOracle private oracle;

    function setUp() public {
        vm.createSelectFork(vm.envString("RPC_URL"), SNAPSHOT_BLOCK);
        oracle = IMorphoOracle(ORACLE);
        require(oracle.BASE_FEED_1() == BASE_FEED, "unexpected base feed");
    }

    function testPositiveButVeryStaleFeedStillProducesOraclePrice() public {
        uint256 baselinePrice = oracle.price();
        require(baselinePrice > 0, "baseline oracle price is zero");

        StaleSyntheticFeed stale = new StaleSyntheticFeed();
        vm.etch(BASE_FEED, address(stale).code);

        uint256 priceWithStaleFeed = oracle.price();
        require(priceWithStaleFeed > 0, "stale feed unexpectedly rejected");
        require(priceWithStaleFeed == baselinePrice, "unexpected price change");

        // This is a local-fork observation: the oracle consumes the positive
        // answer while ignoring the synthetic updatedAt=1 metadata.
    }

    function testNegativeAnswerIsRejected() public {
        NegativeSyntheticFeed negative = new NegativeSyntheticFeed();
        vm.etch(BASE_FEED, address(negative).code);
        vm.expectRevert();
        oracle.price();
    }
}
