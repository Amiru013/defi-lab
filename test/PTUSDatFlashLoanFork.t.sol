// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmFlash {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function store(address target,bytes32 slot,bytes32 value) external;
    function load(address target,bytes32 slot) external view returns(bytes32);
    function warp(uint256 newTimestamp) external;
    function log_named_uint(string calldata key,uint256 value) external;
}
interface IERC20Flash {
    function balanceOf(address) external view returns(uint256);
    function approve(address,uint256) external returns(bool);
    function transfer(address,uint256) external returns(bool);
}
interface IMorphoFlash {
    function flashLoan(address token,uint256 assets,bytes calldata data) external;
}
interface ISYFlash {
    function deposit(address receiver,address tokenIn,uint256 amountTokenToDeposit,uint256 minSharesOut) external payable returns(uint256);
    function redeem(address receiver,uint256 amountSharesToRedeem,address tokenOut,uint256 minTokenOut,bool burnFromInternalBalance) external returns(uint256);
}
interface ICurveFlash {
    function coins(uint256 i) external view returns(address);
    function balances(uint256 i) external view returns(uint256);
    function exchange(int128 i,int128 j,uint256 dx,uint256 minDy) external returns(uint256);
}
interface IPendleMarketFlash {
    function readTokens() external view returns(address,address,address);
    function swapSyForExactPt(address receiver,uint256 exactPtOut,bytes calldata data) external returns(uint256,uint256);
    function swapExactPtForSy(address receiver,uint256 exactPtIn,bytes calldata data) external returns(uint256,uint256);
}
interface IPendleOracleFlash {
    function getPtToAssetRate(address market,uint32 duration) external view returns(uint256);
}

contract PTUSDatFlashLoanFork {
    VmFlash constant vm = VmFlash(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant MORPHO = 0xD5D960E8C380B724a48AC59E2DfF1b2CB4a1eAee;
    address constant USDC = 0x754704Bc059F8C67012fEd69BC8A327a5aafb603;
    address constant USDAT = 0x0Bb150DFa86EA5d7742F07FEfCD8E8edA81D64eF;
    address constant PT = 0xa08A69aB9Dd3B04D0992BC7aFb2c0b907bbdc147;
    address constant CURVE = 0xFd945d71D4E9609a1FAb0aE9c30dA8088E7AEE1E;
    address constant PENDLE_MARKET = 0x88C5D8A908834E44B421CB67aEc9A931782f9538;
    address constant PENDLE_ORACLE = 0x5542be50420E88dd7D5B4a3D488FA6ED82F6DAc2;

    address internal syToken;
    uint256 public callbackStartTimestamp;
    uint256 public callbackEndTimestamp;
    uint256 public spotBefore;
    uint256 public spotAfter;
    uint256 public twapBefore;
    uint256 public twapAfter;
    uint256 public usdcOut;
    uint256 public sySpentToBuy;
    uint256 public syReceivedFromSale;
    uint256 public usdatOut;

    event FlashLoanExecuted(address indexed token,uint256 amount,uint256 morphoBalanceBefore,uint256 morphoBalanceAfter,uint256 timestampBefore,uint256 timestampAfter);
    event FlashLoanRoundTrip(uint256 flashBorrowed,uint256 attackerSeed,uint256 usdatFromCurve,uint256 syMinted,uint256 sySpentToBuyPt,uint256 syReceivedFromSale,uint256 usdatRedeemed,uint256 usdcReturned,uint256 attackerBalanceAfter,uint256 netAttackerPnl,uint256 spotBefore,uint256 spotAfter,uint256 twapBefore,uint256 twapAfter,uint256 elapsedSeconds);

    function setUp() public {
        vm.createSelectFork("https://rpc.monad.xyz");
        require(block.chainid == 143,"not Monad mainnet");
        (syToken,,) = IPendleMarketFlash(PENDLE_MARKET).readTokens();
        require(syToken != address(0),"SY token missing");
    }

    // Confirms that PT collateral held by Morpho is available to its permissionless,
    // zero-fee flashLoan function. No balance is minted or altered in this test.
    function testMorphoFlashLoansRealPTCollateralInventory() public {
        uint256 amount = 10_000 * 1e6;
        uint256 lenderBefore = IERC20Flash(PT).balanceOf(MORPHO);
        require(lenderBefore >= amount,"Morpho PT inventory below test amount");
        uint256 tsBefore = block.timestamp;
        IMorphoFlash(MORPHO).flashLoan(PT,amount,abi.encode(uint8(0),uint256(0)));
        uint256 lenderAfter = IERC20Flash(PT).balanceOf(MORPHO);
        require(lenderAfter == lenderBefore,"PT flash loan not fully repaid");
        require(callbackStartTimestamp == tsBefore && callbackEndTimestamp == tsBefore,"PT flashloan callback was not atomic");
        emit FlashLoanExecuted(PT,amount,lenderBefore,lenderAfter,callbackStartTimestamp,callbackEndTimestamp);
    }

    // Confirms real USDC liquidity can be flash-borrowed and returned to Morpho.
    function testMorphoFlashLoansRealUSDCInventory() public {
        uint256 amount = 1_000 * 1e6;
        uint256 lenderBefore = IERC20Flash(USDC).balanceOf(MORPHO);
        require(lenderBefore >= amount,"Morpho USDC inventory below test amount");
        uint256 tsBefore = block.timestamp;
        IMorphoFlash(MORPHO).flashLoan(USDC,amount,abi.encode(uint8(0),uint256(0)));
        uint256 lenderAfter = IERC20Flash(USDC).balanceOf(MORPHO);
        require(lenderAfter == lenderBefore,"USDC flash loan not fully repaid");
        require(callbackStartTimestamp == tsBefore && callbackEndTimestamp == tsBefore,"USDC flashloan callback was not atomic");
        emit FlashLoanExecuted(USDC,amount,lenderBefore,lenderAfter,callbackStartTimestamp,callbackEndTimestamp);
    }

    // Executes the actual Curve -> SY -> Pendle -> SY -> USDat -> Curve path
    // inside Morpho's callback. A 1 USDC seed is explicitly counted as attacker capital
    // to cover the observed round-trip loss; it is not silently treated as flash liquidity.
    function testFlashLoanFundedPendleRoundTripHasNegativeAttackerPnl() public {
        uint256 flashAmount = 1_000 * 1e6;
        uint256 seed = 1 * 1e6;
        _mintForkOnlyUSDC(seed);
        uint256 initialAttackerBalance = IERC20Flash(USDC).balanceOf(address(this));
        uint256 lenderBefore = IERC20Flash(USDC).balanceOf(MORPHO);
        require(lenderBefore >= flashAmount,"insufficient Morpho USDC inventory");
        uint256 tsBefore = block.timestamp;

        IMorphoFlash(MORPHO).flashLoan(USDC,flashAmount,abi.encode(uint8(1),uint256(500 * 1e6)));

        uint256 finalAttackerBalance = IERC20Flash(USDC).balanceOf(address(this));
        uint256 lenderAfter = IERC20Flash(USDC).balanceOf(MORPHO);
        require(lenderAfter == lenderBefore,"Morpho USDC flash loan not repaid");
        require(callbackStartTimestamp == tsBefore && callbackEndTimestamp == tsBefore,"flashloan callback crossed timestamps");
        require(finalAttackerBalance < initialAttackerBalance,"round trip unexpectedly profitable");
        emit FlashLoanRoundTrip(
            flashAmount,seed,0,0,sySpentToBuy,syReceivedFromSale,usdatOut,usdcOut,
            finalAttackerBalance, int256(finalAttackerBalance)-int256(initialAttackerBalance),
            spotBefore,spotAfter,twapBefore,twapAfter,callbackEndTimestamp-callbackStartTimestamp
        );
    }

    function onMorphoFlashLoan(uint256 assets,bytes calldata data) external {
        require(msg.sender == MORPHO,"callback caller is not Morpho");
        callbackStartTimestamp = block.timestamp;
        (uint8 mode,uint256 ptAmount) = abi.decode(data,(uint8,uint256));
        if (mode == 0) {
            address token = assets == 10_000 * 1e6 ? PT : USDC;
            require(IERC20Flash(token).approve(MORPHO,assets),"flash repayment approval failed");
        } else if (mode == 1) {
            require(assets > 0 && ptAmount > 0,"invalid roundtrip args");
            spotBefore = IPendleOracleFlash(PENDLE_ORACLE).getPtToAssetRate(PENDLE_MARKET,0);
            twapBefore = IPendleOracleFlash(PENDLE_ORACLE).getPtToAssetRate(PENDLE_MARKET,900);

            require(IERC20Flash(USDC).approve(CURVE,type(uint256).max),"USDC Curve approval failed");
            uint256 usdatIn = ICurveFlash(CURVE).exchange(1,0,assets,0);
            require(IERC20Flash(USDAT).approve(syToken,type(uint256).max),"USDat SY approval failed");
            uint256 syMinted = ISYFlash(syToken).deposit(address(this),USDAT,usdatIn,0);
            require(syMinted > 0,"SY deposit failed");
            require(IERC20Flash(syToken).approve(PENDLE_MARKET,type(uint256).max),"SY Pendle approval failed");
            (sySpentToBuy,) = IPendleMarketFlash(PENDLE_MARKET).swapSyForExactPt(address(this),ptAmount,hex"01");
            (syReceivedFromSale,) = IPendleMarketFlash(PENDLE_MARKET).swapExactPtForSy(address(this),ptAmount,hex"01");

            // No time can elapse between price manipulation and repayment inside one flashloan.
            spotAfter = IPendleOracleFlash(PENDLE_ORACLE).getPtToAssetRate(PENDLE_MARKET,0);
            twapAfter = IPendleOracleFlash(PENDLE_ORACLE).getPtToAssetRate(PENDLE_MARKET,900);
            require(twapAfter == twapBefore,"900s TWAP changed inside a single atomic flashloan");

            uint256 syBalance = IERC20Flash(syToken).balanceOf(address(this));
            usdatOut = ISYFlash(syToken).redeem(address(this),syBalance,USDAT,0,false);
            require(IERC20Flash(USDAT).approve(CURVE,type(uint256).max),"USDat Curve exit approval failed");
            usdcOut = ICurveFlash(CURVE).exchange(0,1,usdatOut,0);
            require(IERC20Flash(USDC).approve(MORPHO,assets),"USDC flash repayment approval failed");
            require(IERC20Flash(USDC).balanceOf(address(this)) >= assets,"flashloan cannot be repaid from route plus declared seed");
            emit FlashLoanRoundTrip(
                assets,1e6,usdatIn,syMinted,sySpentToBuy,syReceivedFromSale,usdatOut,usdcOut,
                IERC20Flash(USDC).balanceOf(address(this))-assets,
                int256(IERC20Flash(USDC).balanceOf(address(this))-assets)-int256(1e6),
                spotBefore,spotAfter,twapBefore,twapAfter,block.timestamp-callbackStartTimestamp
            );
        } else {
            revert("unknown callback mode");
        }
        callbackEndTimestamp = block.timestamp;
    }

    function _mintForkOnlyUSDC(uint256 amount) internal {
        // Fork-only seed: Circle FiatTokenV2.2 balance mapping slot 9, totalSupply slot 11.
        bytes32 balanceSlot = keccak256(abi.encode(address(this),uint256(9)));
        uint256 oldBalance = uint256(vm.load(USDC,balanceSlot));
        vm.store(USDC,balanceSlot,bytes32(oldBalance+amount));
        uint256 supply = uint256(vm.load(USDC,bytes32(uint256(11))));
        vm.store(USDC,bytes32(uint256(11)),bytes32(supply+amount));
        require(IERC20Flash(USDC).balanceOf(address(this)) == oldBalance+amount,"fork seed failed");
    }

    function swapCallback(int256 ptToAccount,int256 syToAccount,bytes calldata) external {
        require(msg.sender == PENDLE_MARKET,"not Pendle market");
        if (ptToAccount < 0) require(IERC20Flash(PT).transfer(PENDLE_MARKET,uint256(-ptToAccount)),"PT callback transfer failed");
        if (syToAccount < 0) require(IERC20Flash(syToken).transfer(PENDLE_MARKET,uint256(-syToAccount)),"SY callback transfer failed");
    }
}
