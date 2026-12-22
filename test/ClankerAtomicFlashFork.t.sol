// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "forge-std/Test.sol";
import "../src/ClankerAtomicFlashProbe.sol";

interface IERC20Read { function balanceOf(address) external view returns(uint256); }
interface IUniPriceRead {
 function slot0() external view returns(uint160,int24,uint16,uint16,uint16,uint8,bool);
 function token0() external view returns(address);
}

contract ClankerAtomicFlashForkTest is Test {
 address constant WETH=0x4200000000000000000000000000000000000006;
 address constant USDC=0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913;
 address constant WETH_USDC_POOL=0xd0b53D9277642d899DF5C87A3966A349A798F224;
 ClankerAtomicFlashProbe probe;

 function setUp() public {
   vm.createSelectFork(vm.envString("BASE_RPC_URL"));
   probe = new ClankerAtomicFlashProbe();
 }

 function _usdToWeth(uint256 usd) internal view returns(uint256) {
   IUniPriceRead p=IUniPriceRead(WETH_USDC_POOL);
   (uint160 s,,,,,,)=p.slot0();
   uint256 ratioX18=(uint256(s)*uint256(s)*1e18)>>192;
   uint256 ethUsd;
   if(p.token0()==WETH) ethUsd=ratioX18/1e6;
   else ethUsd=1e30/ratioX18;
   return usd*1e18/ethUsd;
 }
 function _run(uint256 usd) internal {
   uint256 amount=_usdToWeth(usd);
   // Fork-only seed balance covers round-trip loss; net PnL is measured against this exact seed.
   uint256 seed=amount/2;
   vm.deal(address(this),seed);
   probe.fund{value:seed}();
   probe.run(amount);
   uint256 finalBal=IERC20Read(WETH).balanceOf(address(probe));
   int256 pnl=int256(finalBal)-int256(seed);
   emit log_named_uint("USD notional",usd);
   emit log_named_uint("WETH flash amount",amount);
   emit log_named_uint("Aave premium",probe.lastPremium());
   emit log_named_uint("CLANKER bought",probe.lastBought());
   emit log_named_uint("WETH recovered by sell",probe.lastSold());
   emit log_named_int("Net WETH PnL vs seed",pnl);
   emit log_named_uint("Spot sqrt before",probe.sqrtBefore());
   emit log_named_uint("Spot sqrt after buy",probe.sqrtAfterBuy());
   emit log_named_uint("Spot sqrt after sell",probe.sqrtAfterSell());
   emit log_named_int("TWAP 5s cumulative delta before",probe.twap5Before());
   emit log_named_int("TWAP 5s cumulative delta after buy",probe.twap5AfterBuy());
   emit log_named_int("TWAP 60s cumulative delta before",probe.twap60Before());
   emit log_named_int("TWAP 60s cumulative delta after buy",probe.twap60AfterBuy());
   emit log_named_int("TWAP 1800s cumulative delta before",probe.twap1800Before());
   emit log_named_int("TWAP 1800s cumulative delta after buy",probe.twap1800AfterBuy());
   emit log_named_uint("Final WETH",finalBal);
 }

 function testFlash100k() public { _run(100000); }
 function testFlash200k() public { _run(200000); }
 function testFlash300k() public { _run(300000); }
 function testFlash400k() public { _run(400000); }
 function testFlash500k() public { _run(500000); }
 function testFlash750k() public { _run(750000); }
 function testFlash1m() public { _run(1000000); }
 function testFlash100kWithoutSeedCannotRepay() public {
   uint256 amount=_usdToWeth(100000);
   vm.expectRevert();
   probe.run(amount);
 }
}
