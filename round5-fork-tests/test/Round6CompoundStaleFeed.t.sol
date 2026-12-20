// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmRound6 {
    function etch(address target, bytes calldata code) external;
    function expectRevert() external;
}
struct CometAssetInfoRound6 {
    uint8 offset;
    address asset;
    address priceFeed;
    uint64 scale;
    uint64 borrowCollateralFactor;
    uint64 liquidateCollateralFactor;
    uint64 liquidationFactor;
    uint128 supplyCap;
}
interface ICometRound6 {
    function numAssets() external view returns (uint8);
    function getAssetInfo(uint8 i) external view returns (CometAssetInfoRound6 memory);
    function getPrice(address priceFeed) external view returns (uint256);
}
contract MockRound6ChainlinkFeed {
    int256 public immutable answer;
    uint256 public immutable updatedAt;
    constructor(int256 a, uint256 t) { answer=a; updatedAt=t; }
    function latestRoundData() external view returns (uint80,int256,uint256,uint256,uint80) {
        return (1,answer,updatedAt,updatedAt,1);
    }
    function decimals() external pure returns (uint8) { return 8; }
}
contract Round6CompoundStaleFeedTest {
    VmRound6 constant vm = VmRound6(address(uint160(uint256(keccak256("hevm cheat code")))));
    ICometRound6 constant COMET = ICometRound6(0xc3d688B66703497DAA19211EEdff47f25384cdc3);

    function _feed() internal view returns (address) {
        uint8 n=COMET.numAssets();
        require(n>0,"no Comet collateral configured");
        for(uint8 i=0;i<n;i++) {
            CometAssetInfoRound6 memory a=COMET.getAssetInfo(i);
            if(a.priceFeed!=address(0)) return a.priceFeed;
        }
        revert("no collateral price feed found");
    }

    function testCometAcceptsPositiveStaleFeedAnswer() external {
        address feed=_feed();
        vm.etch(feed,address(new MockRound6ChainlinkFeed(123456789,1)).code);
        uint256 consumed=COMET.getPrice(feed);
        require(consumed==123456789,"Comet did not consume positive stale answer");
    }

    function testCometRejectsZeroAndNegativeAnswers() external {
        address feed=_feed();
        vm.etch(feed,address(new MockRound6ChainlinkFeed(0,1)).code);
        vm.expectRevert();
        COMET.getPrice(feed);
        vm.etch(feed,address(new MockRound6ChainlinkFeed(-1,1)).code);
        vm.expectRevert();
        COMET.getPrice(feed);
    }
}
