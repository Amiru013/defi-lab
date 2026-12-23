// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @notice Isolated regression model of the JustLend V1 PriceOracleV1
/// setPriceInternal period/anchor/cap sequence. This is NOT the deployed
/// contract and must not be presented as a fork test.
contract JustLendV1AnchorSequenceModel {
    uint256 public constant MAX_SWING = 1e17; // 10%, mantissa 1e18
    mapping(address => uint256) public price;
    mapping(address => uint256) public anchor;
    mapping(address => uint256) public anchorPeriod;

    function setPricesModel(address[] memory assets, uint256[] memory requested, uint256 period) external {
        require(assets.length == requested.length, "length");
        for (uint256 i; i < assets.length; ++i) {
            address asset = assets[i];
            uint256 a = anchor[asset];
            if (a == 0) a = price[asset];
            uint256 p = requested[i];
            if (a != 0) {
                uint256 delta = p > a ? p - a : a - p;
                require(delta * 1e18 <= a * MAX_SWING, "swing cap");
            }
            price[asset] = p;
            if (period > anchorPeriod[asset]) {
                anchor[asset] = p;
                anchorPeriod[asset] = period;
            }
        }
    }
}

contract JustLendV1AnchorSequenceTest {
    JustLendV1AnchorSequenceModel model;
    address constant JUSDD = address(0xD00D);
    uint256 constant ONE = 1e18;

    function setUp() public {
        model = new JustLendV1AnchorSequenceModel();
        address[] memory assets = new address[](1);
        uint256[] memory prices = new uint256[](1);
        assets[0] = JUSDD;
        prices[0] = ONE;
        model.setPricesModel(assets, prices, 100);
    }

    /// @dev Two individually capped +10% updates in one new-period batch
    /// result in +21% from the previous anchor.
    function testDuplicateAssetCanCompoundTwoTenPercentSteps() public {
        address[] memory assets = new address[](2);
        uint256[] memory prices = new uint256[](2);
        assets[0] = JUSDD;
        assets[1] = JUSDD;
        prices[0] = 1.10e18;
        prices[1] = 1.21e18;
        model.setPricesModel(assets, prices, 101);
        require(model.anchor(JUSDD) == 1.10e18, "first update must roll anchor");
        require(model.price(JUSDD) == 1.21e18, "second update must set price");
        require(model.price(JUSDD) * 100 == 121e18 * 100, "unexpected final price");
    }

    /// @dev The same +21% sequence must not be possible with a single
    /// occurrence in the batch; the second step exceeds the fixed anchor.
    function testSingleUpdateCannotMoveMoreThanTenPercent() public {
        address[] memory assets = new address[](1);
        uint256[] memory prices = new uint256[](1);
        assets[0] = JUSDD;
        prices[0] = 1.21e18;
        (bool ok,) = address(model).call(
            abi.encodeCall(model.setPricesModel, (assets, prices, 101))
        );
        require(!ok, "single +21% update should revert");
    }

    function testCollateralCapacityArithmetic() public pure {
        // At 85% CF, a 21% collateral-price increase implies 102.85%
        // of true-value borrowing capacity, before liquidity/fees/slippage.
        uint256 effectiveCapacity = 1.21e18 * 85 / 100;
        require(effectiveCapacity == 1.0285e18, "capacity arithmetic");
        require(effectiveCapacity > 1e18, "does not cross 100%");
    }
}
