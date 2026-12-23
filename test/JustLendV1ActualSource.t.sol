// SPDX-License-Identifier: MIT
pragma solidity 0.5.12;

// This test imports and executes the upstream JustLend PriceOracleV1 source,
// not a reimplementation. Upstream source blob:
// justlend/justlend-protocol@32747d78b7791a09c7877ee8262ff78aad355880

import "../src/PriceOracleV1.sol";

interface Vm {
    function roll(uint256) external;
    function prank(address) external;
}

contract JustLendV1ActualSourceTest {
    Vm private constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));

    address private constant POSTER = address(uint160(0xBEEF));
    address private constant NON_POSTER = address(uint160(0xCAFE));
    address private constant ASSET = address(uint160(0xA11CE));

    PriceOracleV1 private oracle;

    function setUp() public {
        oracle = new PriceOracleV1(
            POSTER,
            address(0), address(0),
            address(0), address(0)
        );
    }

    function _seedOneToOnePrice() internal {
        vm.roll(1); // period 1
        vm.prank(POSTER);
        uint result = oracle.setPrice(ASSET, 1e18);
        require(result == 0, "initial price rejected");
        require(oracle.assetPrices(ASSET) == 1e18, "initial price mismatch");
    }

    function testDuplicateAssetInOneBatchCompoundsTwoTenPercentSteps() public {
        _seedOneToOnePrice();

        vm.roll(600); // period 2
        address[] memory assets = new address[](2);
        uint[] memory prices = new uint[](2);
        assets[0] = ASSET;
        assets[1] = ASSET;
        prices[0] = 11e17;  // +10% from prior anchor
        prices[1] = 121e16; // +10% from the anchor written by the first loop iteration

        vm.prank(POSTER);
        uint[] memory results = oracle.setPrices(assets, prices);

        require(results.length == 2, "wrong result length");
        require(results[0] == 0 && results[1] == 0, "batch item failed");
        require(oracle.assetPrices(ASSET) == 121e16, "final price is not 1.21");

        (uint anchorPeriod, uint anchorPrice) = oracle.anchors(ASSET);
        require(anchorPeriod == 2, "anchor period mismatch");
        require(anchorPrice == 11e17, "anchor should remain at 1.10");
    }

    function testSingleTwentyOnePercentMoveIsCappedNotReverted() public {
        _seedOneToOnePrice();

        vm.roll(600);
        vm.prank(POSTER);
        uint result = oracle.setPrice(ASSET, 121e16);

        require(result == 0, "capped update should succeed");
        require(oracle.assetPrices(ASSET) == 11e17, "single update was not capped at 1.10");

        (uint anchorPeriod, uint anchorPrice) = oracle.anchors(ASSET);
        require(anchorPeriod == 2, "anchor period mismatch");
        require(anchorPrice == 11e17, "capped price should become anchor");
    }

    function testNonPosterCannotPostDuplicateBatch() public {
        _seedOneToOnePrice();

        vm.roll(600);
        address[] memory assets = new address[](2);
        uint[] memory prices = new uint[](2);
        assets[0] = ASSET;
        assets[1] = ASSET;
        prices[0] = 11e17;
        prices[1] = 121e16;

        vm.prank(NON_POSTER);
        uint[] memory results = oracle.setPrices(assets, prices);

        require(results.length == 1, "unauthorized result shape changed");
        require(results[0] == 1, "non-poster was not rejected");
        require(oracle.assetPrices(ASSET) == 1e18, "unauthorized call changed price");
    }
}
