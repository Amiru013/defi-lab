// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmPT {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function prank(address sender) external;
    function expectRevert() external;
    function warp(uint256 newTimestamp) external;
    function log_named_uint(string calldata key,uint256 value) external;
    function load(address target,bytes32 slot) external view returns(bytes32);
    function store(address target,bytes32 slot,bytes32 value) external;
    function etch(address target,bytes calldata code) external;
}

interface IERC20PT {
    function balanceOf(address account) external view returns(uint256);
    function totalSupply() external view returns(uint256);
    function transfer(address to,uint256 amount) external returns(bool);
    function approve(address spender,uint256 amount) external returns(bool);
}
struct MarketParamsPT { address loanToken; address collateralToken; address oracle; address irm; uint256 lltv; }
interface IMorphoActionsPT {
    function liquidate(MarketParamsPT calldata params,address borrower,uint256 seizedAssets,uint256 repaidShares,bytes calldata data) external returns(uint256,uint256);
    function supplyCollateral(MarketParamsPT calldata params,uint256 assets,address onBehalf,bytes calldata data) external;
    function borrow(MarketParamsPT calldata params,uint256 assets,uint256 shares,address onBehalf,address receiver) external returns(uint256,uint256);
    function withdrawCollateral(MarketParamsPT calldata params,uint256 assets,address onBehalf,address receiver) external;
}
interface IRouterBackupPT {
    function owner() external view returns(address);
    function oracle() external view returns(address);
    function setOracle(address next) external;
}
interface IMetaPT {
    function price() external view returns(uint256);
    function primaryOracle() external view returns(address);
    function backupOracle() external view returns(address);
    function currentOracle() external view returns(address);
    function deviationThreshold() external view returns(uint256);
    function challengeTimelockDuration() external view returns(uint256);
    function healingTimelockDuration() external view returns(uint256);
    function getDeviation() external view returns(uint256);
    function isDeviant() external view returns(bool);
    function challengeExpiresAt() external view returns(uint256);
    function challenge() external;
    function acceptChallenge() external;
}
interface IPendleFeedPT {
    function latestRoundData() external view returns(uint80,int256,uint256,uint256,uint80);
    function decimals() external view returns(uint8);
    function market() external view returns(address);
    function twapDuration() external view returns(uint32);
}
interface IPendleOraclePT {
    function getPtToAssetRate(address market,uint32 duration) external view returns(uint256);
    function getOracleState(address market,uint32 duration) external view returns(bool,uint16,bool);
}
interface ISYPT {
    function getTokensIn() external view returns(address[] memory);
    function getTokensOut() external view returns(address[] memory);
    function previewRedeem(address tokenOut,uint256 amountSharesToRedeem) external view returns(uint256);
    function deposit(address receiver,address tokenIn,uint256 amountTokenToDeposit,uint256 minSharesOut) external payable returns(uint256);
    function redeem(address receiver,uint256 amountSharesToRedeem,address tokenOut,uint256 minTokenOut,bool burnFromInternalBalance) external returns(uint256);
    function isValidTokenOut(address token) external view returns(bool);
    function decimals() external view returns(uint8);
    function symbol() external view returns(string memory);
    function assetInfo() external view returns(uint8,address,uint8);
}
interface ICurveStablePT {
    function coins(uint256 i) external view returns(address);
    function balances(uint256 i) external view returns(uint256);
    function get_dy(int128 i,int128 j,uint256 dx) external view returns(uint256);
    function exchange(int128 i,int128 j,uint256 dx,uint256 minDy) external returns(uint256);
}
interface IPendleMarketPT {
    function swapSyForExactPt(address receiver,uint256 exactPtOut,bytes calldata data) external returns(uint256,uint256);
    function readTokens() external view returns(address,address,address);
    function expiry() external view returns(uint256);
    function swapExactPtForSy(address receiver,uint256 exactPtIn,bytes calldata data) external returns(uint256,uint256);
}
interface IPendleSwapCallbackPT {
    function swapCallback(int256 ptToAccount,int256 syToAccount,bytes calldata data) external;
}
interface IMorphoPT {
    function position(bytes32 id,address user) external view returns(uint256,uint128,uint128);
    function idToMarketParams(bytes32 id) external view returns(address,address,address,address,uint256);
    function market(bytes32 id) external view returns(uint128,uint128,uint128,uint128,uint128,uint128);
    function accrueInterest(MarketParamsPT calldata params) external;
    function isHealthy(MarketParamsPT calldata params,address borrower) external view returns(bool);
}

contract RevertingPrimaryOracleMock {
    function price() external pure returns(uint256) { revert("simulated primary outage"); }
}

contract FixedPrimaryOracleMock {
    uint256 public immutable fixedPrice;
    constructor(uint256 value) { fixedPrice = value; }
    function price() external view returns(uint256) { return fixedPrice; }
}

contract PTUSDatEconomicFork is IPendleSwapCallbackPT {
    VmPT constant vm = VmPT(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant MORPHO = 0xD5D960E8C380B724a48AC59E2DfF1b2CB4a1eAee;
    address constant META = 0x597921a5b5aD74A0Bf573fD7B58F80c383DCdAB2;
    address constant PRIMARY = 0x67cD0fc83D3Eb39808BD3e686d18324Dd269ED6C;
    address constant BACKUP = 0x313C14e7262B59A9366B59692A4e0b140427a723;
    address constant FEED = 0x5346c2C152e471Daad390224491Acd8f6B860977;
    address constant PENDLE_ORACLE = 0x5542be50420E88dd7D5B4a3D488FA6ED82F6DAc2;
    address constant MARKET = 0x88C5D8A908834E44B421CB67aEc9A931782f9538;
    address constant US_DAT = 0x0Bb150DFa86EA5d7742F07FEfCD8E8edA81D64eF;
    address constant CURVE_USDAT_USDC = 0xFd945d71D4E9609a1FAb0aE9c30dA8088E7AEE1E;
    address constant PT = 0xa08A69aB9Dd3B04D0992BC7aFb2c0b907bbdc147;
    address constant ATTACKER = address(0xA771AC);
    uint256 constant EXPECTED_DEVIATION_THRESHOLD = 0.01e18;
    uint256 constant EXPECTED_CHALLENGE_DELAY = 14_400;
    uint256 constant EXPECTED_HEALING_DELAY = 43_200;
    bytes32 constant MARKET_ID = 0x093bd94086b08a013c96dc0776ebf663e9300e742a2c14479211cc35da6c3439;

    address internal syToken;
    event SYTokenRoute(address sy,address token,bool validOut,uint256 previewAmount);
    event SelfFundedManipulation(uint256 usdcInput,uint256 usdatReceived,uint256 ptBought,uint256 sySpent,uint256 syFromSale,uint256 priceBefore,uint256 priceAfter,uint256 twapAfter900);
    event PTAcquisitionImpact(uint256 usdcSpent,uint256 usdatReceived,uint256 syMinted,uint256 sySpentToBuyPt,uint256 syReceivedFromSale,uint256 usdatRedeemed,uint256 usdcReturned,uint256 spotBefore,uint256 spotAfterBuy,uint256 spotAfterSale,uint256 twapAfter900);
    event CurveExit(uint256 usdatReserve,uint256 usdcReserve,uint256 usdatActual,uint256 usdcActual,uint256 quotedUsdc,uint256 actualUsdc);
    event CurveBaseline(uint256 internalUsdat,uint256 internalUsdc,uint256 actualUsdat,uint256 actualUsdc);
    event CurrentLiquiditySnapshot(uint256 blockNumber,uint256 timestamp,uint256 curveUsdatInternal,uint256 curveUsdcInternal,uint256 curveUsdatActual,uint256 curveUsdcActual,uint256 ptTotalSupply,uint256 ptInPendleMarket,uint256 ptInMorpho,uint256 ptInPendleRouter,uint256 ptInCurve,uint256 ptInSY);
    event SYMetadata(uint8 assetType,address assetAddress,uint8 assetDecimals,uint8 syDecimals,string sySymbol,bool usdcValid,uint256 usdcPreview);
    event LiquidationImpact(uint256 ptManipulation,uint256 syFromManipulation,uint256 debtRepaid,uint256 collateralSeized,uint256 syFromSeizedCollateral,uint256 usdatOut,uint256 usdcOut,uint256 collateralLeft,uint256 debtSharesLeft);
    event SpotImpact(uint256 ptIn,uint256 syOut,uint256 spotBefore,uint256 spotAfter,uint256 twapBefore,uint256 twapAfter,uint256 metaBefore,uint256 metaAfter);
    event OracleOutageOperationalImpact(address borrower,uint256 collateralAssets,uint256 borrowShares,bool withdrawalBlocked,bool liquidationBlocked);
    event OracleOutageInterestStress(uint256 outageSeconds,uint256 debtBefore,uint256 debtAfter,uint256 collateralAssets,uint256 recoveredOraclePrice,uint256 collateralValueAtRecovery);
    event OracleRecoveryPriceStress(uint256 priceDropBps,uint256 stressedPrice,uint256 collateralValue,uint256 debtAssets,uint256 grossShortfall);

    function setUp() public {
        vm.createSelectFork("https://rpc.monad.xyz");
        require(block.chainid == 143, "not Monad mainnet fork");
        (syToken,,) = IPendleMarketPT(MARKET).readTokens();
    }

    // Exercise the real deployed MetaOracle as an unprivileged caller on a Monad fork.
    // The test never alters oracle prices or impersonates an owner.
    function testRealMetaOraclePermissionlessChallengeAndTimelock() public {
        IMetaPT meta = IMetaPT(META);
        require(meta.primaryOracle() == PRIMARY, "MetaOracle primary mismatch");
        require(meta.backupOracle() == BACKUP, "MetaOracle backup mismatch");
        require(meta.deviationThreshold() == EXPECTED_DEVIATION_THRESHOLD, "unexpected deviation threshold");
        require(meta.challengeTimelockDuration() == EXPECTED_CHALLENGE_DELAY, "unexpected challenge delay");
        require(meta.healingTimelockDuration() == EXPECTED_HEALING_DELAY, "unexpected healing delay");
        require(IRouterBackupPT(BACKUP).oracle() == PRIMARY, "backup route changed");
        uint256 primaryPrice = IMetaPT(PRIMARY).price();
        uint256 backupPrice = IMetaPT(BACKUP).price();
        uint256 deviation = meta.getDeviation();
        require(meta.price() > 0 && primaryPrice > 0 && backupPrice > 0, "oracle route returned zero");
        require(primaryPrice == backupPrice && deviation == 0, "backup is no longer the same underlying source");
        vm.prank(ATTACKER);
        vm.expectRevert();
        IRouterBackupPT(BACKUP).setOracle(address(0xBEEF));
        require(IRouterBackupPT(BACKUP).oracle() == PRIMARY, "unprivileged caller changed backup route");
        require(deviation <= 1e18, "deviation out of expected bounds");

        if (meta.currentOracle() == PRIMARY) {
            if (meta.isDeviant()) {
                vm.prank(ATTACKER);
                meta.challenge();
                uint256 expiry = meta.challengeExpiresAt();
                require(expiry == block.timestamp + EXPECTED_CHALLENGE_DELAY, "challenge expiry mismatch");
                vm.prank(ATTACKER);
                vm.expectRevert();
                meta.acceptChallenge();
                vm.warp(expiry);
                vm.prank(ATTACKER);
                meta.acceptChallenge();
                require(meta.currentOracle() == BACKUP, "permissionless switch to backup failed");
            } else {
                vm.prank(ATTACKER);
                vm.expectRevert();
                meta.challenge();
                require(meta.currentOracle() == PRIMARY, "attacker switched oracle without deviation");
            }
        } else {
            require(meta.currentOracle() == BACKUP, "current oracle is neither configured source");
            vm.prank(ATTACKER);
            vm.expectRevert();
            meta.challenge();
        }
        emit SpotImpact(0,0,primaryPrice,backupPrice,deviation,meta.price(),meta.currentOracle() == BACKUP ? 1 : 0,0);
    }

    // Fork-only fault injection: the backup router points to PRIMARY,
    // so a primary outage also disables the supposed backup.
    function testMetaOracleBackupFailsWithSameUnderlyingPrimaryOutage() public {
        IMetaPT meta = IMetaPT(META);
        require(meta.primaryOracle() == PRIMARY && meta.backupOracle() == BACKUP, "unexpected MetaOracle sources");
        require(IRouterBackupPT(BACKUP).oracle() == PRIMARY, "backup no longer wraps primary");
        RevertingPrimaryOracleMock reverting = new RevertingPrimaryOracleMock();
        vm.etch(PRIMARY, address(reverting).code);
        vm.expectRevert();
        meta.price();
    }

    // Fork-only operational impact: simulate a primary-source outage while the configured
    // backup still resolves through that same primary. No live chain state is changed.
    function testSharedOracleOutageBlocksMorphoWithdrawAndThirdPartyLiquidation() public {
        address borrower = 0x46e449074B7A2287048E8b770cF866Ed6aFD1bd1;
        (address loan,address collateral,address oracle,address irm,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        require(loan == loanTokenAddress() && collateral == PT && oracle == META && lltv == 0.915e18,
            "unexpected Morpho market configuration");
        MarketParamsPT memory params = MarketParamsPT(loan,collateral,oracle,irm,lltv);
        (,,uint128 collateralAssets) = IMorphoPT(MORPHO).position(MARKET_ID,borrower);
        (,uint128 borrowShares,) = IMorphoPT(MORPHO).position(MARKET_ID,borrower);
        require(collateralAssets > 0 && borrowShares > 0, "selected live borrower has no active position");

        // Replace only the primary oracle bytecode in this fork. The backup router still
        // calls PRIMARY, so MetaOracle.price() must fail through both configured paths.
        RevertingPrimaryOracleMock reverting = new RevertingPrimaryOracleMock();
        vm.etch(PRIMARY, address(reverting).code);
        vm.expectRevert();
        IMetaPT(META).price();

        // The borrower cannot safely withdraw collateral while Morpho cannot value it.
        vm.prank(borrower);
        vm.expectRevert();
        IMorphoActionsPT(MORPHO).withdrawCollateral(params,1,borrower,borrower);

        // A permissionless liquidator also cannot complete a liquidation without a price.
        vm.prank(ATTACKER);
        vm.expectRevert();
        IMorphoActionsPT(MORPHO).liquidate(params,borrower,0,borrowShares,"");

        emit OracleOutageOperationalImpact(borrower,collateralAssets,borrowShares,true,true);
    }

    // Quantify what accumulates while the oracle is unavailable, then stress recovery
    // prices. Interest accrual is independent of the oracle; no synthetic borrower funds
    // or live-chain state changes are used.
    function testOracleOutageDurationInterestAndRecoveryPriceStress() public {
        address borrower = 0x46e449074B7A2287048E8b770cF866Ed6aFD1bd1;
        (address loan,address collateral,address oracle,address irm,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        MarketParamsPT memory params = MarketParamsPT(loan,collateral,oracle,irm,lltv);
        (,,uint128 collateralAssets) = IMorphoPT(MORPHO).position(MARKET_ID,borrower);
        (,uint128 borrowShares,) = IMorphoPT(MORPHO).position(MARKET_ID,borrower);
        require(collateralAssets > 0 && borrowShares > 0, "borrower position missing");
        uint256 recoveredPrice = IMetaPT(META).price();

        (,,uint128 debtAssetsBefore,uint128 debtSharesBefore,,) = IMorphoPT(MORPHO).market(MARKET_ID);
        uint256 debtBefore = (uint256(borrowShares)*debtAssetsBefore + debtSharesBefore - 1)/debtSharesBefore;

        RevertingPrimaryOracleMock reverting = new RevertingPrimaryOracleMock();
        vm.etch(PRIMARY,address(reverting).code);
        vm.expectRevert();
        IMetaPT(META).price();

        uint256[4] memory durations = [uint256(1 hours),uint256(4 hours),uint256(12 hours),uint256(24 hours)];
        for (uint256 i=0;i<durations.length;i++) {
            vm.warp(block.timestamp + durations[i] - (i == 0 ? 0 : durations[i-1]));
            IMorphoPT(MORPHO).accrueInterest(params);
            (,,uint128 debtAssetsAfter,uint128 debtSharesAfter,,) = IMorphoPT(MORPHO).market(MARKET_ID);
            uint256 debtAfter = (uint256(borrowShares)*debtAssetsAfter + debtSharesAfter - 1)/debtSharesAfter;
            emit OracleOutageInterestStress(durations[i],debtBefore,debtAfter,collateralAssets,recoveredPrice,
                uint256(collateralAssets)*recoveredPrice/1e36);
            require(debtAfter >= debtBefore,"debt unexpectedly decreased during outage");
        }

        // Hypothetical price deterioration during the outage, recognized when the
        // source recovers. This is a valuation stress, not a claim that the outage
        // itself changes PT's market price or that this amount is realized bad debt.
        (,,uint128 finalDebtAssets,uint128 finalDebtShares,,) = IMorphoPT(MORPHO).market(MARKET_ID);
        uint256 finalDebt = (uint256(borrowShares)*finalDebtAssets + finalDebtShares - 1)/finalDebtShares;
        uint256[5] memory drops = [uint256(100),uint256(200),uint256(500),uint256(1000),uint256(1500)];
        for (uint256 i=0;i<drops.length;i++) {
            uint256 stressedPrice = recoveredPrice*(10_000-drops[i])/10_000;
            uint256 collateralValue = uint256(collateralAssets)*stressedPrice/1e36;
            uint256 shortfall = finalDebt > collateralValue ? finalDebt-collateralValue : 0;
            emit OracleRecoveryPriceStress(drops[i],stressedPrice,collateralValue,finalDebt,shortfall);
        }

        // At a 2% repricing the real borrower crosses Morpho's liquidation threshold.
        FixedPrimaryOracleMock twoPercentDrop = new FixedPrimaryOracleMock(recoveredPrice*9_800/10_000);
        vm.etch(PRIMARY,address(twoPercentDrop).code);
        require(!IMorphoPT(MORPHO).isHealthy(params,borrower),"2% recovery shock should make borrower liquidatable");

        // At a 10% repricing, aggregate collateral mark-to-oracle value is below debt.
        // This is a gross collateral deficit estimate, not realized bad debt or sale proceeds.
        FixedPrimaryOracleMock tenPercentDrop = new FixedPrimaryOracleMock(recoveredPrice*9_000/10_000);
        vm.etch(PRIMARY,address(tenPercentDrop).code);
        require(!IMorphoPT(MORPHO).isHealthy(params,borrower),"10% recovery shock unexpectedly healthy");
        uint256 tenPercentCollateralValue = uint256(collateralAssets)*recoveredPrice*9_000/10_000/1e36;
        require(finalDebt > tenPercentCollateralValue,"10% shock did not create gross collateral deficit");
    }

    function testLiveBackupRouteAndOwnerAuthorization() public {
        IRouterBackupPT router = IRouterBackupPT(BACKUP);
        address owner = router.owner();
        require(owner == 0x9BEc4DbAdE98251CC20d3C15C27bfdaA45434d4A, "unexpected router owner");
        require(router.oracle() == PRIMARY, "backup no longer routes to primary");

        vm.prank(ATTACKER);
        vm.expectRevert();
        router.setOracle(address(0xBEEF));

        // This impersonation exists only in this local fork test. It proves the owner gate,
        // not that the Safe owner can be bypassed or that a public attacker can sign as the Safe.
        vm.prank(owner);
        router.setOracle(address(0xBEEF));
        require(router.oracle() == address(0xBEEF), "owner setter simulation failed");
    }

    function testPrimaryFeedIsPendleMarket900SecondTwap() public view {
        IPendleFeedPT feed = IPendleFeedPT(FEED);
        require(feed.market() == MARKET, "feed market mismatch");
        require(feed.twapDuration() == 900, "feed TWAP window mismatch");
        require(feed.decimals() == 18, "unexpected feed decimals");

        (uint80 roundId,int256 answer,,uint256 updatedAt,uint80 answeredInRound) = feed.latestRoundData();
        // This Chainlink-compatible adapter intentionally returns roundId=0 and answeredInRound=0.
        require(answer > 0 && updatedAt > 0 && updatedAt <= block.timestamp, "invalid feed answer");
        uint256 directRate = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,900);
        require(uint256(answer) == directRate, "feed answer differs from Pendle 900s rate");

        (bool increaseRequired,uint16 cardinality,bool oldestSatisfied) =
            IPendleOraclePT(PENDLE_ORACLE).getOracleState(MARKET,900);
        require(!increaseRequired && oldestSatisfied && cardinality >= 2, "900s TWAP not ready");
    }

    function testSelfFundedBuyThenSellCannotCreateLiquidation() public {
        address borrower = address(0xB0B0);
        uint256 collateralAmount = 500 * 1e6;
        uint256 ptAmount = 500 * 1e6;

        _mintForkOnlyPTTo(borrower,collateralAmount);
        vm.prank(borrower);
        require(IERC20PT(PT).approve(MORPHO,type(uint256).max),"borrower PT approval failed");
        (address loan,address collateral,address oracle,address irm,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        MarketParamsPT memory params = MarketParamsPT(loan,collateral,oracle,irm,lltv);
        vm.prank(borrower);
        IMorphoActionsPT(MORPHO).supplyCollateral(params,collateralAmount,borrower,"");

        uint256 priceBefore = IMetaPT(META).price();
        uint256 maxBorrow = (collateralAmount * priceBefore / 1e36) * lltv / 1e18;
        uint256 borrowAmount = maxBorrow - 10_000;
        vm.prank(borrower);
        IMorphoActionsPT(MORPHO).borrow(params,borrowAmount,0,borrower,borrower);
        (,uint128 borrowShares,) = IMorphoPT(MORPHO).position(MARKET_ID,borrower);

        // Attacker buys PT using USDC -> Curve USDat -> Pendle SY -> PT.
        uint256 usdcInput = 1_000 * 1e6;
        _mintForkOnlyUSDC(usdcInput);
        ICurveStablePT curve = ICurveStablePT(CURVE_USDAT_USDC);
        require(IERC20PT(loanTokenAddress()).approve(CURVE_USDAT_USDC,type(uint256).max),"attacker USDC approval failed");
        uint256 usdatReceived = curve.exchange(1,0,usdcInput,0);
        require(IERC20PT(US_DAT).approve(syToken,type(uint256).max),"attacker USDat approval failed");
        ISYPT(syToken).deposit(address(this),US_DAT,usdatReceived,0);
        uint256 spotBefore = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,0);
        require(IERC20PT(syToken).approve(MARKET,type(uint256).max),"attacker SY approval failed");
        (uint256 sySpent,) = IPendleMarketPT(MARKET).swapSyForExactPt(address(this),ptAmount,hex"01");
        (uint256 syFromSale,) = IPendleMarketPT(MARKET).swapExactPtForSy(address(this),ptAmount,hex"01");
        vm.warp(block.timestamp + 900);
        uint256 priceAfter = IMetaPT(META).price();
        uint256 twapAfter900 = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,900);
        emit SelfFundedManipulation(usdcInput,usdatReceived,ptAmount,sySpent,syFromSale,priceBefore,priceAfter,twapAfter900);

        // A self-funded same-market buy/sell round trip must not lower the price enough
        // to liquidate the victim. This checks the route without free PT balance injection.
        require(priceAfter >= priceBefore,"same-market round trip unexpectedly lowered oracle");
        vm.expectRevert();
        IMorphoActionsPT(MORPHO).liquidate(params,borrower,0,borrowShares,"");
    }

    function testAcquireAndRoundTripPTWithRealCurveAndPendleLiquidity() public {
        uint256 usdcInput = 1_000 * 1e6;
        uint256 ptAmount = 500 * 1e6;
        _mintForkOnlyUSDC(usdcInput);
        ICurveStablePT curve = ICurveStablePT(CURVE_USDAT_USDC);
        require(curve.coins(0) == US_DAT && curve.coins(1) == loanTokenAddress(),"unexpected Curve coin ordering");
        require(IERC20PT(loanTokenAddress()).approve(CURVE_USDAT_USDC,type(uint256).max),"USDC Curve approval failed");
        uint256 usdatReceived = curve.exchange(1,0,usdcInput,0);

        require(IERC20PT(US_DAT).approve(syToken,type(uint256).max),"USDat SY approval failed");
        uint256 syMinted = ISYPT(syToken).deposit(address(this),US_DAT,usdatReceived,0);
        uint256 spotBefore = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,0);
        require(IERC20PT(syToken).approve(MARKET,type(uint256).max),"SY Pendle approval failed");
        (uint256 sySpent,) = IPendleMarketPT(MARKET).swapSyForExactPt(address(this),ptAmount,hex"01");
        uint256 spotAfterBuy = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,0);
        (uint256 syReceivedFromSale,) = IPendleMarketPT(MARKET).swapExactPtForSy(address(this),ptAmount,hex"01");
        uint256 spotAfterSale = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,0);
        vm.warp(block.timestamp + 900);
        uint256 twapAfter900 = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,900);
        uint256 remainingSy = IERC20PT(syToken).balanceOf(address(this));
        uint256 usdatRedeemed = ISYPT(syToken).redeem(address(this),remainingSy,US_DAT,0,false);
        require(IERC20PT(US_DAT).approve(CURVE_USDAT_USDC,type(uint256).max),"USDat exit approval failed");
        uint256 usdcReturned = ICurveStablePT(CURVE_USDAT_USDC).exchange(0,1,usdatRedeemed,0);
        emit PTAcquisitionImpact(usdcInput,usdatReceived,syMinted,sySpent,syReceivedFromSale,usdatRedeemed,usdcReturned,spotBefore,spotAfterBuy,spotAfterSale,twapAfter900);
        require(usdatReceived > 0 && syMinted > 0 && sySpent > 0 && syReceivedFromSale > 0,"PT acquisition route failed");
    }

    function testCurrentLiquidityAndPTInventorySnapshot() public {
        ICurveStablePT curve = ICurveStablePT(CURVE_USDAT_USDC);
        require(curve.coins(0) == US_DAT && curve.coins(1) == loanTokenAddress(),"unexpected Curve coin ordering");
        emit CurrentLiquiditySnapshot(
            block.number,
            block.timestamp,
            curve.balances(0),
            curve.balances(1),
            IERC20PT(US_DAT).balanceOf(CURVE_USDAT_USDC),
            IERC20PT(loanTokenAddress()).balanceOf(CURVE_USDAT_USDC),
            IERC20PT(PT).totalSupply(),
            IERC20PT(PT).balanceOf(MARKET),
            IERC20PT(PT).balanceOf(MORPHO),
            IERC20PT(PT).balanceOf(0x888888888889758F76e7103c6CbF23ABbF58F946),
            IERC20PT(PT).balanceOf(CURVE_USDAT_USDC),
            IERC20PT(PT).balanceOf(syToken)
        );
    }

    function testSYRedemptionRoutesAndUSDCExit() public {
        ISYPT sy = ISYPT(syToken);
        address[] memory tokensOut = sy.getTokensOut();
        (uint8 assetType,address assetAddress,uint8 assetDecimals) = sy.assetInfo();
        ICurveStablePT curve = ICurveStablePT(CURVE_USDAT_USDC);
        emit CurveBaseline(curve.balances(0),curve.balances(1),IERC20PT(US_DAT).balanceOf(CURVE_USDAT_USDC),IERC20PT(loanTokenAddress()).balanceOf(CURVE_USDAT_USDC));
        uint256 probeShares = 1_000 * 1e6;
        for (uint256 i=0;i<tokensOut.length;i++) {
            emit SYTokenRoute(syToken,tokensOut[i],true,sy.previewRedeem(tokensOut[i],probeShares));
        }
        emit SYTokenRoute(syToken,loanTokenAddress(),sy.isValidTokenOut(loanTokenAddress()),0);
        emit SYMetadata(assetType,assetAddress,assetDecimals,sy.decimals(),sy.symbol(),sy.isValidTokenOut(loanTokenAddress()),0);
    }

    function testMorphoMarketUsesExpectedPTOracleAndLLTV() public view {
        (address loan,address collateral,address oracle,,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        require(loan == 0x754704Bc059F8C67012fEd69BC8A327a5aafb603, "loan token mismatch");
        require(collateral == PT, "collateral mismatch");
        require(oracle == META, "Morpho oracle mismatch");
        require(lltv == 0.915e18, "LLTV mismatch");
        (uint128 supplyAssets,,uint128 borrowAssets,,,) = _marketState();
        require(supplyAssets > borrowAssets, "unexpected market accounting");
    }

    function _marketState() internal view returns(uint128,uint128,uint128,uint128,uint128,uint128) {
        return IMorphoPT(MORPHO).market(MARKET_ID);
    }

    function testPendleSpotCanMoveBut900SecondTwapNeedsTime() public {
        IPendleOraclePT oracle = IPendleOraclePT(PENDLE_ORACLE);
        uint256 twapBefore = oracle.getPtToAssetRate(MARKET,900);
        uint256 spotBefore = oracle.getPtToAssetRate(MARKET,0);
        uint256 metaBefore = IMetaPT(META).price();

        // A fork-local PT balance is used only to measure the AMM's mechanical price
        // impact. It is not treated as attacker funding or as a profit result.
        uint256 ptIn = 10_000 * 1e6;
        _mintForkOnlyPT(ptIn);
        (uint256 syOut,) = IPendleMarketPT(MARKET).swapExactPtForSy(address(this),ptIn,hex"01");
        require(syOut > 0, "Pendle swap returned no SY");

        uint256 spotAfter = oracle.getPtToAssetRate(MARKET,0);
        uint256 twapSameBlock = oracle.getPtToAssetRate(MARKET,900);
        require(spotAfter != spotBefore, "spot did not move after PT sale");
        require(twapSameBlock == twapBefore, "900s TWAP moved immediately");

        vm.warp(block.timestamp + 900);
        uint256 twapAfterWindow = oracle.getPtToAssetRate(MARKET,900);
        require(twapAfterWindow != twapBefore, "900s TWAP did not reflect sustained spot shift");
        uint256 metaAfter = IMetaPT(META).price();
        require(metaAfter != metaBefore, "Morpho oracle did not reflect sustained TWAP shift");
        emit SpotImpact(ptIn,syOut,spotBefore,spotAfter,twapBefore,twapAfterWindow,metaBefore,metaAfter);
    }

    function testSustainedPendleMoveCanFlipNearLimitMorphoBorrowHealth() public {
        (address loan,address collateral,address oracle,address irm,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        require(loan == 0x754704Bc059F8C67012fEd69BC8A327a5aafb603 && collateral == PT && oracle == META,
            "unexpected Morpho params");
        MarketParamsPT memory params = MarketParamsPT(loan,collateral,oracle,irm,lltv);

        uint256 collateralAmount = 10_000 * 1e6;
        uint256 ptForManipulation = 10_000 * 1e6;
        _mintForkOnlyPT(collateralAmount + ptForManipulation);
        require(IERC20PT(PT).approve(MORPHO,type(uint256).max),"PT approval failed");
        IMorphoActionsPT(MORPHO).supplyCollateral(params,collateralAmount,address(this),"");

        uint256 priceBefore = IMetaPT(META).price();
        uint256 collateralValue = collateralAmount * priceBefore / 1e36;
        uint256 maxBorrow = collateralValue * lltv / 1e18;
        uint256 borrowAmount = maxBorrow - 10_000; // 0.01 USDC below the pre-manipulation limit
        IMorphoActionsPT(MORPHO).borrow(params,borrowAmount,0,address(this),address(this));

        // Sell the separately injected PT amount to move Pendle's market price down.
        IPendleMarketPT(MARKET).swapExactPtForSy(address(this),ptForManipulation,hex"01");
        vm.warp(block.timestamp + 900);
        uint256 priceAfter = IMetaPT(META).price();
        require(priceAfter < priceBefore,"Morpho oracle did not fall after sustained Pendle move");

        vm.expectRevert();
        IMorphoActionsPT(MORPHO).withdrawCollateral(params,1,address(this),address(this));
    }

    function testManipulatedOracleEnablesThirdPartyLiquidationAndMeasuresSaleProceeds() public {
        (address loan,address collateral,address oracle,address irm,uint256 lltv) =
            IMorphoPT(MORPHO).idToMarketParams(MARKET_ID);
        MarketParamsPT memory params = MarketParamsPT(loan,collateral,oracle,irm,lltv);

        uint256 collateralAmount = 10_000 * 1e6;
        uint256 ptForManipulation = 10_000 * 1e6;
        _mintForkOnlyPT(collateralAmount + ptForManipulation);
        require(IERC20PT(PT).approve(MORPHO,type(uint256).max),"PT approval failed");
        IMorphoActionsPT(MORPHO).supplyCollateral(params,collateralAmount,address(this),"");

        uint256 priceBefore = IMetaPT(META).price();
        uint256 maxBorrow = (collateralAmount * priceBefore / 1e36) * lltv / 1e18;
        uint256 borrowAmount = maxBorrow - 10_000;
        IMorphoActionsPT(MORPHO).borrow(params,borrowAmount,0,address(this),address(this));

        uint256 spotBefore = IPendleOraclePT(PENDLE_ORACLE).getPtToAssetRate(MARKET,0);
        (uint256 syFromManipulation,) = IPendleMarketPT(MARKET).swapExactPtForSy(address(this),ptForManipulation,hex"01");
        vm.warp(block.timestamp + 900);
        uint256 priceAfter = IMetaPT(META).price();
        require(priceAfter < priceBefore,"price did not fall");

        (uint256 supplyShares,uint128 borrowShares,uint128 collateralBefore) =
            IMorphoPT(MORPHO).position(MARKET_ID,address(this));
        require(borrowShares > 0 && collateralBefore == collateralAmount,"borrower position mismatch");

        uint256 debtToRepay = borrowAmount + 10_000; // cushion for share rounding/interest
        _mintForkOnlyUSDC(debtToRepay);
        require(IERC20PT(loan).approve(MORPHO,type(uint256).max),"USDC approval failed");

        (uint256 seized,uint256 repaid) =
            IMorphoActionsPT(MORPHO).liquidate(params,address(this),0,borrowShares,"");
        require(seized > 0 && repaid > 0,"liquidation returned zero");
        (,,uint128 collateralLeft) = IMorphoPT(MORPHO).position(MARKET_ID,address(this));
        (,uint128 debtSharesLeft,) = _position();
        uint256 syFromSeized;
        if (seized > 0) (syFromSeized,) = IPendleMarketPT(MARKET).swapExactPtForSy(address(this),seized,hex"01");
        uint256 totalSy = syFromManipulation + syFromSeized;
        uint256 usdatOut = ISYPT(syToken).redeem(address(this),totalSy,US_DAT,0,false);
        require(IERC20PT(US_DAT).approve(CURVE_USDAT_USDC,type(uint256).max),"USDat approval failed");
        ICurveStablePT curve = ICurveStablePT(CURVE_USDAT_USDC);
        require(curve.coins(0) == US_DAT && curve.coins(1) == loanTokenAddress(),"unexpected Curve coin ordering");
        uint256 usdatReserve = curve.balances(0);
        uint256 usdcReserve = curve.balances(1);
        uint256 usdcQuote = curve.get_dy(0,1,usdatOut);
        uint256 usdcOut = curve.exchange(0,1,usdatOut,0);
        emit CurveExit(usdatReserve,usdcReserve,IERC20PT(US_DAT).balanceOf(CURVE_USDAT_USDC),IERC20PT(loanTokenAddress()).balanceOf(CURVE_USDAT_USDC),usdcQuote,usdcOut);
        require(usdcOut > 0 && usdcOut <= usdcQuote,"Curve USDat-USDC output invalid");

        emit LiquidationImpact(ptForManipulation,syFromManipulation,repaid,seized,syFromSeized,usdatOut,usdcOut,collateralLeft,debtSharesLeft);
        require(debtSharesLeft == 0,"debt shares remain after full-share liquidation");
        require(collateralLeft + seized == collateralBefore,"collateral accounting mismatch");
        require(spotBefore > 0 && supplyShares == 0,"unexpected test state");
    }

    function _position() internal view returns(uint256,uint128,uint128) {
        return IMorphoPT(MORPHO).position(MARKET_ID,address(this));
    }

    function _mintForkOnlyUSDC(uint256 amount) internal {
        // Circle FiatTokenV2.2 official storage tests: balanceAndBlacklistStates mapping slot 9,
        // totalSupply slot 11. Mutations are isolated to this local fork.
        bytes32 balanceSlot = keccak256(abi.encode(address(this),uint256(9)));
        uint256 oldBalance = uint256(vm.load(loanTokenAddress(),balanceSlot));
        vm.store(loanTokenAddress(),balanceSlot,bytes32(oldBalance + amount));
        uint256 supply = uint256(vm.load(loanTokenAddress(),bytes32(uint256(11))));
        vm.store(loanTokenAddress(),bytes32(uint256(11)),bytes32(supply + amount));
        require(_balanceOf(loanTokenAddress(),address(this)) == oldBalance + amount,"fork USDC balance injection failed");
    }

    function loanTokenAddress() internal pure returns(address) {
        return 0x754704Bc059F8C67012fEd69BC8A327a5aafb603;
    }

    function _mintForkOnlyPT(uint256 amount) internal {
        _mintForkOnlyPTTo(address(this),amount);
    }

    function _mintForkOnlyPTTo(address account,uint256 amount) internal {
        // PendleERC20 layout from verified source: balances mapping at slot 0;
        // totalSupply(uint248) and reentrancy status(uint8) packed in slot 2.
        bytes32 balanceSlot = keccak256(abi.encode(account,uint256(0)));
        uint256 oldBalance = uint256(vm.load(PT,balanceSlot));
        vm.store(PT,balanceSlot,bytes32(oldBalance + amount));
        uint256 packed = uint256(vm.load(PT,bytes32(uint256(2))));
        uint248 supply = uint248(packed);
        uint8 status = uint8(packed >> 248);
        vm.store(PT,bytes32(uint256(2)),bytes32(uint256(uint248(supply + uint248(amount))) | (uint256(status) << 248)));
        require(_balanceOf(PT,account) == oldBalance + amount,"fork PT balance injection failed");
    }

    function _balanceOf(address token,address account) internal view returns(uint256 value) {
        (bool ok,bytes memory data) = token.staticcall(abi.encodeWithSignature("balanceOf(address)",account));
        require(ok,"balanceOf failed");
        value = abi.decode(data,(uint256));
    }

    function swapCallback(int256 ptToAccount,int256 syToAccount,bytes calldata) external {
        require(msg.sender == MARKET, "callback caller is not Pendle market");
        // In Pendle's callback convention, negative values are amounts owed by caller.
        if (ptToAccount < 0) {
            require(IERC20PT(PT).transfer(MARKET,uint256(-ptToAccount)),"PT transfer failed");
        }
        if (syToAccount < 0) {
            require(IERC20PT(syToken).transfer(MARKET,uint256(-syToAccount)),"SY transfer failed");
        }
    }
}
