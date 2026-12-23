// SPDX-License-Identifier: MIT
pragma solidity 0.5.12;

import "../../vendor/justlend/tronscan_verified/PriceOracle.sol";

interface VmVerified {
    function roll(uint256) external;
    function prank(address) external;
}

contract PriceOracleVerifiedSourceTest {
    VmVerified private constant vm = VmVerified(address(uint160(uint256(keccak256("hevm cheat code")))));
    PriceOracle private oracle;
    address private constant ASSET = address(0xD00D);
    address private constant STRANGER = address(0xBEEF);

    function setUp() public {
        oracle = new PriceOracle(address(this), address(0), address(0), address(0), address(0));
        vm.roll(1200);
        address[] memory assets = new address[](1);
        uint[] memory prices = new uint[](1);
        assets[0] = ASSET;
        prices[0] = 1e18;
        uint[] memory result = oracle.setPrices(assets, prices);
        require(result.length == 1 && result[0] == 0, "initial anchor failed");
    }

    function testVerifiedSourceDuplicateAssetCanCompoundTwoTenPercentSteps() public {
        vm.roll(1800);
        address[] memory assets = new address[](2);
        uint[] memory prices = new uint[](2);
        assets[0] = ASSET;
        assets[1] = ASSET;
        prices[0] = 11e17;
        prices[1] = 121e16;
        uint[] memory result = oracle.setPrices(assets, prices);
        require(result.length == 2 && result[0] == 0 && result[1] == 0, "setPrices failed");
        (uint anchorPeriod, uint anchorPrice) = oracle.anchors(ASSET);
        require(anchorPeriod == 4, "anchor period mismatch");
        require(anchorPrice == 11e17, "anchor should remain first update");
        require(oracle.assetPrices(ASSET) == 121e16, "final price mismatch");
    }

    function testVerifiedSourceSingleTwentyOnePercentMoveIsCapped() public {
        vm.roll(1800);
        address[] memory assets = new address[](1);
        uint[] memory prices = new uint[](1);
        assets[0] = ASSET;
        prices[0] = 121e16;
        uint[] memory result = oracle.setPrices(assets, prices);
        require(result.length == 1 && result[0] == 0, "setPrices unexpectedly failed");
        require(oracle.assetPrices(ASSET) == 11e17, "single update was not capped");
    }

    function testVerifiedSourceRejectsNonPoster() public {
        vm.roll(1800);
        address[] memory assets = new address[](1);
        uint[] memory prices = new uint[](1);
        assets[0] = ASSET;
        prices[0] = 11e17;
        vm.prank(STRANGER);
        uint[] memory result = oracle.setPrices(assets, prices);
        require(result.length == 1 && result[0] == 1, "unauthorized caller accepted");
        require(oracle.assetPrices(ASSET) == 1e18, "unauthorized call changed price");
    }
}
