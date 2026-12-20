// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface Vm {
    function etch(address target, bytes calldata code) external;
    function warp(uint256 timestamp) external;
    function record() external;
    function accesses(address target) external returns (bytes32[] memory reads, bytes32[] memory writes);
    function load(address target, bytes32 slot) external view returns (bytes32);
    function envOr(string calldata name, address defaultValue) external view returns (address);
    function store(address target, bytes32 slot, bytes32 value) external;
}

struct MarketParams {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}
interface IMorphoBlueRound5 {
    function idToMarketParams(bytes32 id) external view returns (address,address,address,address,uint256);
    function market(bytes32 id) external view returns (uint128,uint128,uint128,uint128,uint128,uint128);
    function position(bytes32 id,address user) external view returns (uint256,uint128,uint128);
    function accrueInterest(MarketParams memory marketParams) external;
    function liquidate(MarketParams memory marketParams,address borrower,uint256 seizedAssets,uint256 repaidShares,bytes calldata data) external returns (uint256,uint256);
    function supplyCollateral(MarketParams memory marketParams,uint256 assets,address onBehalf,bytes calldata data) external;
    function borrow(MarketParams memory marketParams,uint256 assets,uint256 shares,address onBehalf,address receiver) external returns (uint256,uint256);
    function repay(MarketParams memory marketParams,uint256 assets,uint256 shares,address onBehalf,bytes calldata data) external returns (uint256,uint256);
    function withdrawCollateral(MarketParams memory marketParams,uint256 assets,address onBehalf,address receiver) external;
}
interface IFeedConfigRound5 {
    function BASE_FEED_1() external view returns (address);
}
interface IMetaOracle {
    function primaryOracle() external view returns (address);
    function backupOracle() external view returns (address);
    function currentOracle() external view returns (address);
    function challengeExpiresAt() external view returns (uint256);
    function healingExpiresAt() external view returns (uint256);
    function challengeTimelockDuration() external view returns (uint256);
    function healingTimelockDuration() external view returns (uint256);
    function isPrimary() external view returns (bool);
    function isBackup() external view returns (bool);
    function isChallenged() external view returns (bool);
    function isHealing() external view returns (bool);
    function isDeviant() external view returns (bool);
    function getDeviation() external view returns (uint256);
    function price() external view returns (uint256);
    function challenge() external;
    function revokeChallenge() external;
    function acceptChallenge() external;
    function heal() external;
    function revokeHealing() external;
    function acceptHealing() external;
}

interface IERC20View {
    function balanceOf(address) external view returns (uint256);
}

interface IERC20Ops {
    function balanceOf(address) external view returns (uint256);
    function approve(address,uint256) external returns (bool);
}
interface IMorphoFlash {
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}
interface IQuoterV2Round6 {
    function quoteExactInput(bytes calldata path,uint256 amountIn) external returns (uint256 amountOut,uint160[] memory sqrtPriceX96AfterList,uint32[] memory initializedTicksCrossedList,uint256 gasEstimate);
}
contract MorphoFlashReceiver {
    address public immutable morpho;
    constructor(address m) { morpho = m; }
    function run(address token, uint256 assets) external returns (uint256 beforeBalance, uint256 afterBalance) {
        beforeBalance = IERC20Ops(token).balanceOf(address(this));
        IMorphoFlash(morpho).flashLoan(token, assets, abi.encode(token));
        afterBalance = IERC20Ops(token).balanceOf(address(this));
    }
    function onMorphoFlashLoan(uint256 assets, bytes calldata data) external {
        require(msg.sender == morpho, "callback caller is not Morpho");
        address token = abi.decode(data, (address));
        (bool ok, bytes memory ret) = token.call(abi.encodeWithSignature("approve(address,uint256)", morpho, assets));
        require(ok && (ret.length == 0 || abi.decode(ret, (bool))), "approval failed");
    }
}
interface ISusds {
    function totalSupply() external view returns (uint256);
    function totalAssets() external view returns (uint256);
    function convertToAssets(uint256) external view returns (uint256);
    function convertToShares(uint256) external view returns (uint256);
}

contract MockPriceOracle {
    uint256 public immutable fixedPrice;
    constructor(uint256 p) { fixedPrice = p; }
    function price() external view returns (uint256) { return fixedPrice; }
}

contract Round5MorphoBaseStatefulTest {
    event SyntheticLiquidationExecuted(address indexed borrower,uint256 priceBefore,uint256 priceAfter,uint256 repaidAssets,uint256 seizedAssets,int256 grossOracleEdge,uint256 gasUsed);
    event LiquidationExitQuote(address indexed borrower,uint256 seizedCollateral,uint256 repaidLoan,uint256 quoteOut,int256 grossPnl,uint256 liquidationGasEstimate,uint256 swapGasEstimate,uint256 baseFeeWei,uint256 gasCostLoanToken,int256 netAfterBaseFee,bool gasConversionQuoted,bytes path);
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    IMetaOracle constant META = IMetaOracle(0xF4b17C79492d68775e22e8Dd0a2Bb22854A39A47);
    uint256 constant UNIT = 1e36;

    function _setPrices(uint256 p, uint256 b) internal {
        vm.etch(META.primaryOracle(), address(new MockPriceOracle(p)).code);
        vm.etch(META.backupOracle(), address(new MockPriceOracle(b)).code);
    }

    function testPinnedBorrowerLiquidationAfterSyntheticMetaOracleSwitch() external {
        address borrower = vm.envOr("BORROWER", address(0));
        require(borrower != address(0), "no indexed borrower supplied by scenario step");
        IMorphoBlueRound5 morpho = IMorphoBlueRound5(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        (address loanToken,address collateralToken,address oracle,address irm,uint256 lltv) = morpho.idToMarketParams(
            0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354
        );
        MarketParams memory params = MarketParams(loanToken,collateralToken,oracle,irm,lltv);
        (uint256 supplyShares,uint128 borrowShares,uint128 collateral) = morpho.position(
            0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354,borrower
        );
        require(borrowShares > 0 && collateral > 0, "indexed borrower has no pinned-block debt/collateral");
        uint256 priceBefore = META.price();
        address backup = META.backupOracle();
        address backupFeed = IFeedConfigRound5(backup).BASE_FEED_1();
        vm.etch(backupFeed, address(new MockChainlinkFeed(99000000, 1)).code);
        require(META.isDeviant(), "synthetic 1% feed divergence not detected");
        META.challenge();
        vm.warp(META.challengeExpiresAt());
        META.acceptChallenge();
        require(META.isBackup(), "backup oracle not selected");
        morpho.accrueInterest(params);
        (,,uint128 totalBorrowAssets,uint128 totalBorrowShares,,) = morpho.market(
            0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354
        );
        uint256 denominator = uint256(totalBorrowShares) + 1e6;
        uint256 debtAssets = (uint256(borrowShares) * (uint256(totalBorrowAssets) + 1) + denominator - 1) / denominator;
        uint256 maxDebt = (uint256(collateral) * META.price() / 1e36) * lltv / 1e18;
        require(maxDebt < debtAssets, "pinned borrower remains healthy after synthetic shock");
        uint256 repayShares = uint256(borrowShares) / 10;
        if (repayShares == 0) repayShares = borrowShares;
        uint256 repayAssets = (repayShares * (uint256(totalBorrowAssets) + 1) + denominator - 1) / denominator;
        uint256 funding = repayAssets * 2;
        _setTokenBalanceFromMorpho(loanToken,funding);
        require(IERC20Ops(loanToken).approve(address(morpho),funding), "USDC approval failed");
        uint256 gasStart = gasleft();
        (uint256 seizedAssets,uint256 repaidAssets) = morpho.liquidate(params,borrower,0,repayShares,"");
        uint256 gasUsed = gasStart - gasleft();
        require(seizedAssets > 0 && repaidAssets > 0, "liquidation did not settle");
        uint256 seizedValue = seizedAssets * META.price() / 1e36;
        int256 grossEdge = int256(seizedValue) - int256(repaidAssets);
        emit SyntheticLiquidationExecuted(borrower,priceBefore,META.price(),repaidAssets,seizedAssets,grossEdge,gasUsed);
        (uint256 quoteOut,uint256 swapGas,bytes memory path) = _bestExitQuote(collateralToken,loanToken,seizedAssets);
        uint256 gasCostWei = (gasUsed + swapGas) * block.basefee;
        (bool gasQuoteOk,uint256 gasCostLoan) = _quoteWethGasCost(loanToken,gasCostWei);
        int256 grossPnl = int256(quoteOut) - int256(repaidAssets);
        int256 netPnl = gasQuoteOk ? grossPnl - int256(gasCostLoan) : grossPnl;
        emit LiquidationExitQuote(borrower,seizedAssets,repaidAssets,quoteOut,grossPnl,gasUsed,swapGas,block.basefee,gasCostLoan,netPnl,gasQuoteOk,path);
    }

    function _bestExitQuote(address collateral,address loan,uint256 amountIn) internal returns (uint256 bestOut,uint256 bestGas,bytes memory bestPath) {
        address quoter = block.chainid == 8453
            ? address(0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a)
            : address(0x61fFE014bA17989E743c5F6cB21bF9697530B21e);
        require(quoter.code.length > 0,"Uniswap QuoterV2 unavailable on fork");
        uint24[4] memory fees = [uint24(100),uint24(500),uint24(3000),uint24(10000)];
        address[3] memory mids;
        uint256 midCount;
        if(block.chainid == 8453) {
            mids[0] = address(0x4200000000000000000000000000000000000006);
            midCount = 1;
        } else {
            mids[0] = address(0xdc035D45d973E3EC169d2276DDab16f1e407384F);
            mids[1] = address(0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2);
            mids[2] = address(0xA0b86991c6218b36c1d19d4a2e9eb0ce3606eb48);
            midCount = 3;
        }
        for(uint256 i=0;i<fees.length;i++) {
            bytes memory directPath = abi.encodePacked(collateral,fees[i],loan);
            try IQuoterV2Round6(quoter).quoteExactInput(directPath,amountIn) returns (uint256 out,uint160[] memory,uint32[] memory,uint256 gasEstimate) {
                if(out>bestOut){bestOut=out;bestGas=gasEstimate;bestPath=directPath;}
            } catch {}
        }
        for(uint256 m=0;m<midCount;m++) {
            if(mids[m]==collateral || mids[m]==loan) continue;
            for(uint256 i=0;i<fees.length;i++) for(uint256 j=0;j<fees.length;j++) {
                bytes memory multiPath = abi.encodePacked(collateral,fees[i],mids[m],fees[j],loan);
                try IQuoterV2Round6(quoter).quoteExactInput(multiPath,amountIn) returns (uint256 out,uint160[] memory,uint32[] memory,uint256 gasEstimate) {
                    if(out>bestOut){bestOut=out;bestGas=gasEstimate;bestPath=multiPath;}
                } catch {}
            }
        }
    }

    function _quoteWethGasCost(address loan,uint256 gasCostWei) internal returns (bool ok,uint256 costInLoan) {
        if(gasCostWei==0) return (true,0);
        address quoter = block.chainid == 8453
            ? address(0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a)
            : address(0x61fFE014bA17989E743c5F6cB21bF9697530B21e);
        address weth = block.chainid == 8453
            ? address(0x4200000000000000000000000000000000000006)
            : address(0xC02aaA39b223FE8D0A0e5C4F27eAD9083C756Cc2);
        uint24[4] memory fees = [uint24(100),uint24(500),uint24(3000),uint24(10000)];
        for(uint256 i=0;i<fees.length;i++) {
            bytes memory p = abi.encodePacked(weth,fees[i],loan);
            try IQuoterV2Round6(quoter).quoteExactInput(p,gasCostWei) returns (uint256 out,uint160[] memory,uint32[] memory,uint256) {
                if(out>0) return (true,out);
            } catch {}
        }
        return (false,0);
    }

    function _setTokenBalanceFromMorpho(address token,uint256 amount) internal {
        address whale = address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb);
        vm.record();
        uint256 whaleBalance = IERC20Ops(token).balanceOf(whale);
        (bytes32[] memory reads,) = vm.accesses(token);
        bool found;
        for (uint256 slotIndex = 0; slotIndex < 64; slotIndex++) {
            bytes32 whaleSlot = keccak256(abi.encode(whale,slotIndex));
            bool observed;
            for (uint256 j = 0; j < reads.length; j++) if (reads[j] == whaleSlot) observed = true;
            if (observed && uint256(vm.load(token,whaleSlot)) == whaleBalance) {
                bytes32 receiverSlot = keccak256(abi.encode(address(this),slotIndex));
                vm.store(token,receiverSlot,bytes32(amount));
                require(IERC20Ops(token).balanceOf(address(this)) == amount, "synthetic loan-token balance not set");
                found = true;
                break;
            }
        }
        require(found, "could not resolve loan-token balance mapping slot");
    }

    function testCollateralBorrowRepayWithdrawRoundTrip() external {
        IMorphoBlueRound5 morpho = IMorphoBlueRound5(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        bytes32 marketId = 0x54cf9be57fdfa6457a660991907434ff9d295c465a603a50126ff647d50b7354;
        (address loanToken,address collateralToken,address oracle,address irm,uint256 lltv) = morpho.idToMarketParams(marketId);
        MarketParams memory params = MarketParams(loanToken,collateralToken,oracle,irm,lltv);
        uint256 collateralAmount = 1000e18;
        _setTokenBalanceFromMorpho(collateralToken,collateralAmount);
        (bool approveOk,bytes memory approveRet) = collateralToken.call(abi.encodeWithSignature("approve(address,uint256)",address(morpho),collateralAmount));
        require(approveOk && (approveRet.length == 0 || abi.decode(approveRet,(bool))), "collateral approval failed");
        morpho.supplyCollateral(params,collateralAmount,address(this),"");
        (uint256 borrowedAssets,uint256 borrowedShares) = morpho.borrow(params,100e6,0,address(this),address(this));
        require(borrowedAssets > 0 && borrowedShares > 0, "borrow failed");
        _setTokenBalanceFromMorpho(loanToken,borrowedAssets+100);
        (bool repayApproveOk,bytes memory repayApproveRet) = loanToken.call(abi.encodeWithSignature("approve(address,uint256)",address(morpho),borrowedAssets+100));
        require(repayApproveOk && (repayApproveRet.length == 0 || abi.decode(repayApproveRet,(bool))), "loan-token repay approval failed");
        (uint256 repaidAssets,uint256 repaidShares) = morpho.repay(params,0,borrowedShares,address(this),"");
        require(repaidAssets > 0 && repaidShares == borrowedShares, "repay did not clear debt shares");
        (,,uint128 remainingCollateral) = morpho.position(marketId,address(this));
        require(remainingCollateral == collateralAmount, "collateral accounting changed unexpectedly");
        morpho.withdrawCollateral(params,collateralAmount,address(this),address(this));
        (,,remainingCollateral) = morpho.position(marketId,address(this));
        require(remainingCollateral == 0, "collateral withdrawal incomplete");
    }

    function testMorphoFlashLoanCallbackRepaysExactAmount() external {
        address loanToken = 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913;
        uint256 available = IERC20Ops(loanToken).balanceOf(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        uint256 amount = available / 1000;
        require(amount > 0, "no flash liquidity");
        MorphoFlashReceiver receiver = new MorphoFlashReceiver(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        (uint256 beforeBalance, uint256 afterBalance) = receiver.run(loanToken, amount);
        require(beforeBalance == afterBalance, "flash loan not fully repaid");
    }

    function testPermissionlessChallengeAcceptAndHealingCycleOnFork() external {
        _setPrices(UNIT, UNIT * 102 / 100);
        require(META.isPrimary(), "primary not initially active");
        require(META.isDeviant(), "synthetic deviation not detected");
        META.challenge();
        uint256 challengeEnd = META.challengeExpiresAt();
        require(challengeEnd > block.timestamp, "challenge timer not started");
        vm.warp(challengeEnd);
        META.acceptChallenge();
        require(META.isBackup(), "backup not selected after challenge");
        _setPrices(UNIT, UNIT);
        require(!META.isDeviant(), "reconvergence not detected");
        META.heal();
        uint256 healingEnd = META.healingExpiresAt();
        require(healingEnd > block.timestamp, "healing timer not started");
        vm.warp(healingEnd);
        META.acceptHealing();
        require(META.isPrimary(), "primary not restored after healing");
    }

    function testChallengeCanBeRevokedAfterReconvergence() external {
        _setPrices(UNIT, UNIT * 102 / 100);
        META.challenge();
        require(META.isChallenged(), "challenge not active");
        _setPrices(UNIT, UNIT);
        META.revokeChallenge();
        require(!META.isChallenged(), "challenge not revoked");
        require(META.isPrimary(), "unexpected oracle switch");
    }

    function testHealingCanBeRevokedIfDeviationReturns() external {
        _setPrices(UNIT, UNIT * 102 / 100);
        META.challenge();
        vm.warp(META.challengeExpiresAt());
        META.acceptChallenge();
        _setPrices(UNIT, UNIT);
        META.heal();
        require(META.isHealing(), "healing not active");
        _setPrices(UNIT, UNIT * 102 / 100);
        META.revokeHealing();
        require(!META.isHealing(), "healing not revoked");
        require(META.isBackup(), "backup should remain active");
    }

    function testNoChallengeWhenFeedsAreWithinThreshold() external {
        _setPrices(UNIT, UNIT * 1001 / 1000);
        require(!META.isDeviant(), "small deviation unexpectedly deviant");
        (bool ok,) = address(META).call(abi.encodeWithSignature("challenge()"));
        require(!ok, "challenge accepted below threshold");
    }
}

interface IOraclePrice {
    function price() external view returns (uint256);
}
contract MockChainlinkFeed {
    int256 public immutable answer;
    uint256 public immutable updatedAt;
    constructor(int256 a, uint256 u) { answer = a; updatedAt = u; }
    function decimals() external pure returns (uint8) { return 8; }
    function latestRoundData() external view returns (uint80,int256,uint256,uint256,uint80) {
        return (uint80(77), answer, 1, updatedAt, uint80(77));
    }
}
contract Round5SusdsStatefulTest {
    Vm constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant SUSDS = 0xa3931d71877C0E7a3148CB7Eb4463524FEc27fbD;
    address constant USDS = 0xdC035D45d973E3EC169d2276DDab16f1e407384F;
    bytes32 constant EIP1967_IMPLEMENTATION_SLOT =
        0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc;

    function _findUsdsBalanceSlot(uint256 expected) internal returns (bytes32 found) {
        vm.record();
        uint256 observed = IERC20View(USDS).balanceOf(SUSDS);
        require(observed == expected, "balance changed during slot discovery");
        (bytes32[] memory reads,) = vm.accesses(USDS);
        uint256 matches;
        for (uint256 i = 0; i < reads.length; i++) {
            bytes32 slot = reads[i];
            if (slot == EIP1967_IMPLEMENTATION_SLOT) continue;
            if (uint256(vm.load(USDS, slot)) == expected) {
                found = slot;
                matches++;
            }
        }
        require(matches == 1, "could not uniquely identify USDS balance slot");
    }

    event PinnedPositionLiquidationExecuted(address indexed borrower,uint256 oraclePrice,uint256 repaidAssets,uint256 seizedAssets,int256 grossOracleEdge,uint256 gasUsed);

    function testCollateralBorrowRepayWithdrawRoundTrip() external {
        IMorphoBlueRound5 morpho = IMorphoBlueRound5(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        bytes32 marketId = 0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96;
        (address loanToken,address collateralToken,address oracle,address irm,uint256 lltv) = morpho.idToMarketParams(marketId);
        MarketParams memory params = MarketParams(loanToken,collateralToken,oracle,irm,lltv);
        uint256 collateralAmount = 1000e18;
        _setUsdtBalanceFromMorpho(collateralToken,collateralAmount);
        (bool approveOk,bytes memory approveRet) = collateralToken.call(abi.encodeWithSignature("approve(address,uint256)",address(morpho),collateralAmount));
        require(approveOk && (approveRet.length == 0 || abi.decode(approveRet,(bool))), "sUSDS collateral approval failed");
        morpho.supplyCollateral(params,collateralAmount,address(this),"");
        (uint256 borrowedAssets,uint256 borrowedShares) = morpho.borrow(params,100e6,0,address(this),address(this));
        require(borrowedAssets > 0 && borrowedShares > 0, "sUSDS borrow failed");
        _setUsdtBalanceFromMorpho(loanToken,borrowedAssets+100);
        (bool repayApproveOk,bytes memory repayApproveRet) = loanToken.call(abi.encodeWithSignature("approve(address,uint256)",address(morpho),borrowedAssets+100));
        require(repayApproveOk && (repayApproveRet.length == 0 || abi.decode(repayApproveRet,(bool))), "USDT repay approval failed");
        (uint256 repaidAssets,uint256 repaidShares) = morpho.repay(params,0,borrowedShares,address(this),"");
        require(repaidAssets > 0 && repaidShares == borrowedShares, "sUSDS repay did not clear debt shares");
        (,,uint128 remainingCollateral) = morpho.position(marketId,address(this));
        require(remainingCollateral == collateralAmount, "sUSDS collateral accounting changed unexpectedly");
        morpho.withdrawCollateral(params,collateralAmount,address(this),address(this));
        (,,remainingCollateral) = morpho.position(marketId,address(this));
        require(remainingCollateral == 0, "sUSDS collateral withdrawal incomplete");
    }

    function testPinnedUnhealthyBorrowerLiquidationAtForkPrice() external {
        address borrower = vm.envOr("BORROWER", address(0));
        require(borrower != address(0), "no indexed sUSDS borrower supplied by scenario step");
        IMorphoBlueRound5 morpho = IMorphoBlueRound5(address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb));
        bytes32 marketId = 0x26b178d49895f80ca3c39b2745efc4cd9adcddfcc73dae93e531e86977ec4d96;
        (address loanToken,address collateralToken,address oracle,address irm,uint256 lltv) = morpho.idToMarketParams(marketId);
        MarketParams memory params = MarketParams(loanToken,collateralToken,oracle,irm,lltv);
        (uint256 supplyShares,uint128 borrowShares,uint128 collateral) = morpho.position(marketId,borrower);
        require(borrowShares > 0 && collateral > 0, "indexed sUSDS borrower has no pinned-block debt/collateral");
        uint256 oraclePrice = IOraclePrice(oracle).price();
        morpho.accrueInterest(params);
        (,,uint128 totalBorrowAssets,uint128 totalBorrowShares,,) = morpho.market(marketId);
        uint256 denominator = uint256(totalBorrowShares) + 1e6;
        uint256 debtAssets = (uint256(borrowShares) * (uint256(totalBorrowAssets) + 1) + denominator - 1) / denominator;
        uint256 maxDebt = (uint256(collateral) * oraclePrice / 1e36) * lltv / 1e18;
        require(maxDebt < debtAssets, "selected borrower is healthy at pinned oracle price");
        uint256 repayShares = uint256(borrowShares) / 10;
        if (repayShares == 0) repayShares = borrowShares;
        uint256 repayAssets = (repayShares * (uint256(totalBorrowAssets) + 1) + denominator - 1) / denominator;
        uint256 funding = repayAssets * 2;
        _setUsdtBalanceFromMorpho(loanToken,funding);
        (bool approveOk,bytes memory approveRet) = loanToken.call(abi.encodeWithSignature("approve(address,uint256)",address(morpho),funding));
        require(approveOk && (approveRet.length == 0 || abi.decode(approveRet,(bool))), "USDT approval failed");
        uint256 gasStart = gasleft();
        (uint256 seizedAssets,uint256 repaidAssets) = morpho.liquidate(params,borrower,0,repayShares,"");
        uint256 gasUsed = gasStart - gasleft();
        require(seizedAssets > 0 && repaidAssets > 0, "sUSDS liquidation did not settle");
        uint256 seizedValue = seizedAssets * oraclePrice / 1e36;
        int256 grossEdge = int256(seizedValue) - int256(repaidAssets);
        emit PinnedPositionLiquidationExecuted(borrower,oraclePrice,repaidAssets,seizedAssets,grossEdge,gasUsed);
    }

    function _setUsdtBalanceFromMorpho(address token,uint256 amount) internal {
        address whale = address(0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb);
        vm.record();
        uint256 whaleBalance = IERC20Ops(token).balanceOf(whale);
        (bytes32[] memory reads,) = vm.accesses(token);
        bool found;
        for (uint256 slotIndex = 0; slotIndex < 64; slotIndex++) {
            bytes32 whaleSlot = keccak256(abi.encode(whale,slotIndex));
            bool observed;
            for (uint256 j = 0; j < reads.length; j++) if (reads[j] == whaleSlot) observed = true;
            if (observed && uint256(vm.load(token,whaleSlot)) == whaleBalance) {
                bytes32 receiverSlot = keccak256(abi.encode(address(this),slotIndex));
                vm.store(token,receiverSlot,bytes32(amount));
                require(IERC20Ops(token).balanceOf(address(this)) == amount, "synthetic USDT balance not set");
                found = true;
                break;
            }
        }
        require(found, "could not resolve USDT balance mapping slot");
    }

    function testOracleAcceptsSyntheticStalePositiveFeedAnswer() external {
        address baseFeed = 0xfF30586cD0F29eD462364C7e81375FC0C71219b1;
        vm.etch(baseFeed, address(new MockChainlinkFeed(99995777, 1)).code);
        uint256 price = IOraclePrice(0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C).price();
        require(price > 0, "stale positive answer unexpectedly rejected or zeroed");
    }

    function testOracleAcceptsZeroFeedAnswerAndReturnsZeroPrice() external {
        address baseFeed = 0xfF30586cD0F29eD462364C7e81375FC0C71219b1;
        vm.etch(baseFeed, address(new MockChainlinkFeed(0, 1)).code);
        uint256 price = IOraclePrice(0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C).price();
        require(price == 0, "zero answer behavior changed");
    }

    function testOracleRejectsNegativeFeedAnswer() external {
        address baseFeed = 0xfF30586cD0F29eD462364C7e81375FC0C71219b1;
        vm.etch(baseFeed, address(new MockChainlinkFeed(-1, 1)).code);
        (bool ok,) = address(0x1C7DBd66dF93594bA08af8e72c75Ba2004d92F9C).staticcall(
            abi.encodeWithSignature("price()")
        );
        require(!ok, "negative answer unexpectedly accepted");
    }

    function testMorphoFlashLoanCallbackRepaysExactAmount() external {
        address morpho = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
        address loanToken = 0xdAC17F958D2ee523a2206206994597C13D831ec7;
        uint256 available = IERC20Ops(loanToken).balanceOf(morpho);
        uint256 amount = available / 1000;
        require(amount > 0, "no flash liquidity");
        MorphoFlashReceiver receiver = new MorphoFlashReceiver(morpho);
        (uint256 beforeBalance, uint256 afterBalance) = receiver.run(loanToken, amount);
        require(beforeBalance == afterBalance, "flash loan not fully repaid");
    }

    function testDirectDonationDoesNotChangeShareConversionOrAccounting() external {
        ISusds vault = ISusds(SUSDS);
        uint256 shares = 1e18;
        uint256 beforeRate = vault.convertToAssets(shares);
        uint256 beforeAssets = vault.totalAssets();
        uint256 beforeBalance = IERC20View(USDS).balanceOf(SUSDS);
        bytes32 balanceSlot = _findUsdsBalanceSlot(beforeBalance);
        uint256 donation = 1e18;
        vm.store(USDS, balanceSlot, bytes32(beforeBalance + donation));
        require(IERC20View(USDS).balanceOf(SUSDS) == beforeBalance + donation, "synthetic donation not applied");
        require(vault.convertToAssets(shares) == beforeRate, "donation changed share conversion");
        require(vault.totalAssets() == beforeAssets, "donation changed vault accounting");
        vm.store(USDS, balanceSlot, bytes32(beforeBalance));
        require(IERC20View(USDS).balanceOf(SUSDS) == beforeBalance, "baseline balance not restored");
        require(vault.convertToAssets(shares) == beforeRate, "conversion changed after restore");
    }

    function testShareAssetConversionsAreMonotonicAndRoundDown() external view {
        ISusds vault = ISusds(SUSDS);
        uint256[8] memory amounts = [uint256(1), 1e6, 1e12, 1e15, 1e18, 1e21, 1e24, 1e27];
        uint256 lastAssets;
        for (uint256 i = 0; i < amounts.length; i++) {
            uint256 assets = vault.convertToAssets(amounts[i]);
            require(assets >= lastAssets, "convertToAssets not monotonic");
            lastAssets = assets;
            uint256 shares = vault.convertToShares(assets);
            require(shares <= amounts[i], "round trip minted excess shares");
        }
    }

    function testTotalAssetsMatchesFullSupplyConversion() external view {
        ISusds vault = ISusds(SUSDS);
        require(vault.totalAssets() == vault.convertToAssets(vault.totalSupply()), "totalAssets mismatch");
    }
}
