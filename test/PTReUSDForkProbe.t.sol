// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmPTReUSD {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
}
interface IERC20PTReUSD {
    function balanceOf(address) external view returns (uint256);
    function decimals() external view returns (uint8);
    function transfer(address,uint256) external returns (bool);
}
interface IMorphoPTReUSD {
    function idToMarketParams(bytes32 id) external view returns (address,address,address,address,uint256);
    function market(bytes32 id) external view returns (uint128,uint128,uint128,uint128,uint128,uint128);
    function flashLoan(address token,uint256 assets,bytes calldata data) external;
}
interface IOraclePTReUSD { function price() external view returns (uint256); }
interface IAggregatorPTReUSD {
    function decimals() external view returns (uint8);
    function description() external view returns (string memory);
    function latestRoundData() external view returns (uint80,int256,uint256,uint256,uint80);
}
interface IOjoPTFeedReUSD {
    function FEED_1() external view returns (address);
    function FEED_2() external view returns (address);
    function getActiveOracle() external view returns (address);
    function STALENESS_THRESHOLD() external view returns (uint256);
    function latestRoundData() external view returns (uint80,int256,uint256,uint256,uint80);
}
interface IPendleMarketPTReUSD {
    function expiry() external view returns (uint256);
    function readTokens() external view returns (address,address,address);
    function observe(uint32[] calldata secondsAgos) external view returns (uint216[] memory);
    function _storage() external view returns (int128 totalPt,int128 totalSy,uint96 lastLnImpliedRate,uint16 observationIndex,uint16 observationCardinality,uint16 observationCardinalityNext);
    function swapExactPtForSy(address receiver,uint256 exactPtIn,bytes calldata data) external returns (uint256,uint256);
}
interface ISYPTReUSD {
    function exchangeRate() external view returns (uint256);
    function getTokensIn() external view returns (address[] memory);
    function previewDeposit(address tokenIn,uint256 amountTokenToDeposit) external view returns (uint256);
    function deposit(address receiver,address tokenIn,uint256 amountTokenToDeposit,uint256 minSharesOut) external returns (uint256);
    function redeem(address receiver,uint256 amountShares,address tokenOut,uint256 minTokenOut,bool burnFromInternalBalance) external returns (uint256);
}
interface IYieldTokenPTReUSD is IERC20PTReUSD {
    function mintPY(address receiverPT,address receiverYT) external returns (uint256);
    function redeemPY(address receiver) external returns (uint256);
}
struct PendleOrderPTReUSD {
    uint256 salt; uint256 expiry; uint256 nonce; uint8 orderType; address token;
    address YT; address maker; address receiver; uint256 makingAmount;
    uint256 lnImpliedRate; uint256 failSafeRate; bytes permit;
}
struct PendleFillOrderPTReUSD { PendleOrderPTReUSD order; bytes signature; uint256 makingAmount; }
struct PendleLimitDataPTReUSD {
    address limitRouter; uint256 epsSkipMarket;
    PendleFillOrderPTReUSD[] normalFills;
    PendleFillOrderPTReUSD[] flashFills;
    bytes optData;
}
interface IPendleRouterPTReUSD {
    function swapExactYtForSy(address receiver,address market,uint256 exactYtIn,uint256 minSyOut,PendleLimitDataPTReUSD calldata limit)
        external returns (uint256 netSyOut,uint256 netSyFee);
}
interface IPYIndexPTReUSD {
    function pyIndexStored() external view returns (uint256);
    function pyIndexLastUpdatedBlock() external view returns (uint256);
    function doCacheIndexSameBlock() external view returns (bool);
}

contract PTReUSDForkProbe {
    struct TokenizationSnapshot {
        uint256 flashloanAmount;
        uint256 returnedAmount;
        uint256 syOut;
        uint256 pyMinted;
        uint96 spotAfter;
        uint256 oracleAfter;
        bool routerSucceeded;
    }
    VmPTReUSD constant vm = VmPTReUSD(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant MORPHO = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
    address constant USDT = 0xdAC17F958D2ee523a2206206994597C13D831ec7;
    address constant REUSD = 0x5086bf358635B81D8C47C66d1C8b9E567Db70c72;
    address constant YT_TOKEN = 0x953eF92d2FbFdB204f3004Ed6E45a7a45e63b58D;
    address constant PENDLE_ROUTER = 0x888888888889758F76e7103c6CbF23ABbF58F946;
    address constant PENDLE_LIMIT_ROUTER = 0x000000000000c9B3E2C3Ec88B1B4c0cD853f4321;
    address constant PT_REUSD = 0x5fa2b8E778eefC416811cD13322faC6eB36f29E0;
    address constant ORACLE = 0x500c08C14004dc62934be8923db02B47bA07E27f;
    address constant PENDLE_MARKET = 0x081e16e607D66C87066Ec56aa82dc98844BCB411;
    address constant SY_TOKEN = 0xE57Ba57c2392C89cbf04eA24a53308daD964AE1E;
    address constant PY_INDEX = 0x953eF92d2FbFdB204f3004Ed6E45a7a45e63b58D;
    bytes32 constant MARKET_ID = 0xcafdf03ed1f5eeb2cce2107dd0ba55faa56b86757b8b4737dccc3b0734acf7ec;
    uint256 constant LLTV = 0.915e18;
    uint256 internal callbackCount;
    address internal expectedFlashLoanToken;
    uint256 internal probeReUsdReturned;
    uint256 internal probeSyOut;
    uint256 internal probePyMinted;
    uint96 internal probeSpotLnRate;
    uint256 internal probeOraclePrice;
    bool internal probeRouterSucceeded;
    error OracleSnapshot(uint256 price,uint96 spotLnRate);
    error TokenizationAttackSnapshot(TokenizationSnapshot snapshot);

    event ForkMarketSnapshot(uint256 indexed blockNumber,address loanToken,address collateralToken,address oracle,uint256 lltv,uint256 oraclePrice,uint256 supplyAssets,uint256 borrowAssets,uint256 lastUpdate,uint256 morphoUsdtBalance);
    event OracleFeedSnapshot(address indexed feed,uint8 decimals,uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound,uint256 blockTimestamp,uint256 ageSeconds,bool timestampMissing,bool timestampInFuture);
    event FeedMeta(address indexed feed,bool descriptionAvailable,string description);
    event PendleInputSnapshot(uint256 expiry,uint256 exchangeRate,uint256 pyIndex,uint256 pyIndexUpdatedBlock,bool cacheSameBlock);
    event FlashLoanRepaid(uint256 amount,uint256 lenderBalanceBefore,uint256 lenderBalanceAfter);
    event PendleTwapSnapshot(uint32 secondsAgo,uint216 cumulativeNow,uint216 cumulativePast,uint256 avgLnRate);
    event OjoDependencySnapshot(address feed1,address feed2,address activeOracle,uint256 stalenessThreshold,int256 answer1,int256 answer2,int256 wrapperAnswer);
    event FlashLoanInventorySnapshot(address indexed token,uint256 lenderBalance,uint256 requestedAmount,bool attempted,bool repaid);
    event SpotSensitivitySnapshot(uint256 ptSold,uint256 oraclePriceBefore,uint256 oraclePriceAfter,uint96 spotLnRateAfter,uint256 oracleDeltaBps);
    event SYInputTokenSnapshot(address indexed token,uint8 decimals,uint256 morphoBalance,uint256 previewSharesFor1000Tokens);
    event ReUSDTokenizationRoundTrip(uint256 flashloanAmount,uint256 syMinted,uint256 pyMinted,uint256 syRedeemed,uint256 reUsdReturned,int256 netDelta);
    event ReUSDPTYTRouteResult(uint256 flashloanAmount,uint256 reUsdReturned,uint256 syOut,uint256 pyMinted,bool routerSucceeded);
    event ReUSDPTYTRouteOracle(uint96 spotLnRateBefore,uint96 spotLnRateAfter,uint256 oraclePriceBefore,uint256 oraclePriceAfter);

    function setUp() public {
        vm.createSelectFork(vm.envString("RPC_URL"));
        require(block.chainid == 1, "wrong chain");
    }

    function testForkReadsExactPTReUSDMarketAndOracle() public {
        (address loan,address collateral,address oracle,,uint256 lltv) = IMorphoPTReUSD(MORPHO).idToMarketParams(MARKET_ID);
        require(loan == USDT, "loan token mismatch");
        require(collateral == PT_REUSD, "collateral token mismatch");
        require(oracle == ORACLE, "oracle mismatch");
        require(lltv == LLTV, "LLTV mismatch");
        require(IERC20PTReUSD(USDT).decimals() == 6, "USDT decimals mismatch");
        uint256 oraclePrice = IOraclePTReUSD(ORACLE).price();
        require(oraclePrice > 0, "oracle returned zero");
        (uint128 supplyAssets,,uint128 borrowAssets,,uint128 lastUpdate,) = IMorphoPTReUSD(MORPHO).market(MARKET_ID);
        emit ForkMarketSnapshot(block.number,loan,collateral,oracle,lltv,oraclePrice,supplyAssets,borrowAssets,lastUpdate,IERC20PTReUSD(USDT).balanceOf(MORPHO));
    }

    function testOracleFeedFreshnessAndPendleRateInputs() public {
        _checkOjoDependencies();
        uint256 expiry = IPendleMarketPTReUSD(PENDLE_MARKET).expiry();
        uint256 exchangeRate = ISYPTReUSD(SY_TOKEN).exchangeRate();
        uint256 pyIndex = IPYIndexPTReUSD(PY_INDEX).pyIndexStored();
        uint256 updatedBlock = IPYIndexPTReUSD(PY_INDEX).pyIndexLastUpdatedBlock();
        bool sameBlockCache = IPYIndexPTReUSD(PY_INDEX).doCacheIndexSameBlock();
        require(expiry > block.timestamp, "PT market already expired");
        require(exchangeRate > 0 && pyIndex > 0, "Pendle rate input is zero");
        emit PendleInputSnapshot(expiry,exchangeRate,pyIndex,updatedBlock,sameBlockCache);
        uint32[] memory ago = new uint32[](2);
        ago[0] = 0;
        ago[1] = 900;
        uint216[] memory cumulative = IPendleMarketPTReUSD(PENDLE_MARKET).observe(ago);
        require(cumulative.length == 2, "unexpected Pendle observation response");
        uint256 avgLnRate = (uint256(cumulative[0])-uint256(cumulative[1]))/900;
        emit PendleTwapSnapshot(900,cumulative[0],cumulative[1],avgLnRate);
    }

    // Check whether Morpho itself has inventory that can fund atomic tests
    // using the target collateral or Pendle SY, without fabricating balances.
    function testSYSupportedDepositAssetsAndFlashloanAvailability() public {
        address[] memory tokensIn = ISYPTReUSD(SY_TOKEN).getTokensIn();
        require(tokensIn.length != 0,"SY has no deposit assets");
        for (uint256 i=0;i<tokensIn.length;i++) {
            address token = tokensIn[i];
            uint8 tokenDecimals = IERC20PTReUSD(token).decimals();
            require(tokenDecimals <= 18,"unexpected token decimals");
            uint256 amount = 1_000 * (10 ** tokenDecimals);
            uint256 previewShares = ISYPTReUSD(SY_TOKEN).previewDeposit(token,amount);
            emit SYInputTokenSnapshot(token,tokenDecimals,IERC20PTReUSD(token).balanceOf(MORPHO),previewShares);
        }
    }

    function testMorphoFlashLoanInventoryForPendleAssets() public {
        _tryFlashLoan(PT_REUSD,1_000e18);
        _tryFlashLoan(SY_TOKEN,1_000e18);
        _tryFlashLoan(REUSD,100_000e18);
        _tryFlashLoan(USDT,100_000e6);
    }

    function testPendleSpotManipulationDoesNotMoveOracleWithinFlashloan() public {
        _probeSpot(10_000e18);
        _probeSpot(100_000e18);
        _probeSpot(250_000e18);
    }

    function _probeSpot(uint256 ptAmount) internal {
        uint256 priceBefore = IOraclePTReUSD(ORACLE).price();
        (bool ok,bytes memory result) = address(this).call(
            abi.encodeWithSelector(this.probeSellPT.selector,ptAmount)
        );
        require(!ok,"probe transaction unexpectedly completed");
        require(result.length == 68,"unexpected OracleSnapshot revert payload");
        bytes4 selector;
        uint256 priceAfter;
        uint96 spotLnRateAfter;
        assembly {
            selector := mload(add(result,32))
            priceAfter := mload(add(result,36))
            spotLnRateAfter := mload(add(result,68))
        }
        require(selector == OracleSnapshot.selector,"unexpected probe revert selector");
        uint256 deltaBps = priceBefore == 0 ? 0 :
            (priceAfter > priceBefore ? (priceAfter-priceBefore)*10_000/priceBefore : (priceBefore-priceAfter)*10_000/priceBefore);
        emit SpotSensitivitySnapshot(ptAmount,priceBefore,priceAfter,spotLnRateAfter,deltaBps);
    }

    function probeSellPT(uint256 ptAmount) external {
        require(msg.sender == address(this),"self-call only");
        expectedFlashLoanToken = PT_REUSD;
        IMorphoPTReUSD(MORPHO).flashLoan(PT_REUSD,ptAmount,abi.encode(uint8(1)));
        revert("expected diagnostic rollback");
    }

    function _tryFlashLoan(address token,uint256 amount) internal {
        uint256 lenderBefore = IERC20PTReUSD(token).balanceOf(MORPHO);
        if (lenderBefore < amount) {
            emit FlashLoanInventorySnapshot(token,lenderBefore,amount,false,false);
            return;
        }
        uint256 borrowerBefore = IERC20PTReUSD(token).balanceOf(address(this));
        uint256 callbacksBefore = callbackCount;
        expectedFlashLoanToken = token;
        IMorphoPTReUSD(MORPHO).flashLoan(token,amount,bytes(""));
        uint256 lenderAfter = IERC20PTReUSD(token).balanceOf(MORPHO);
        uint256 borrowerAfter = IERC20PTReUSD(token).balanceOf(address(this));
        require(callbackCount == callbacksBefore+1,"flashloan callback not observed");
        require(lenderAfter == lenderBefore,"flashloan lender balance not restored");
        require(borrowerAfter == borrowerBefore,"borrower retained flashloan funds");
        expectedFlashLoanToken = address(0);
        emit FlashLoanInventorySnapshot(token,lenderBefore,amount,true,true);
    }

    function _tokenizeAndRedeemReUSD(uint256 reUsdAmount) internal {
        (address sy,address pt,address yt) = IPendleMarketPTReUSD(PENDLE_MARKET).readTokens();
        require(sy == SY_TOKEN && pt == PT_REUSD && yt == YT_TOKEN,"Pendle token map mismatch");
        (bool ok,bytes memory ret) = REUSD.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),SY_TOKEN,reUsdAmount));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"reUSD SY approval failed");
        uint256 syMinted = ISYPTReUSD(SY_TOKEN).deposit(address(this),REUSD,reUsdAmount,0);
        (ok,ret) = SY_TOKEN.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),YT_TOKEN,syMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"SY transfer to YT failed");
        uint256 pyMinted = IYieldTokenPTReUSD(YT_TOKEN).mintPY(address(this),address(this));
        (ok,ret) = PT_REUSD.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),YT_TOKEN,pyMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"PT transfer to YT failed");
        (ok,ret) = YT_TOKEN.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),YT_TOKEN,pyMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"YT transfer to itself failed");
        uint256 syRedeemed = IYieldTokenPTReUSD(YT_TOKEN).redeemPY(address(this));
        uint256 reUsdReturned = ISYPTReUSD(SY_TOKEN).redeem(address(this),syRedeemed,REUSD,0,false);
        emit ReUSDTokenizationRoundTrip(reUsdAmount,syMinted,pyMinted,syRedeemed,reUsdReturned,int256(reUsdReturned)-int256(reUsdAmount));
    }

    function _tokenizeSellPTAndYT(uint256 reUsdAmount) internal {
        (address sy,address pt,address yt) = IPendleMarketPTReUSD(PENDLE_MARKET).readTokens();
        require(sy == SY_TOKEN && pt == PT_REUSD && yt == YT_TOKEN,"Pendle token map mismatch");
        (bool ok,bytes memory ret) = REUSD.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),SY_TOKEN,reUsdAmount));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"reUSD SY approval failed");
        uint256 syMinted = ISYPTReUSD(SY_TOKEN).deposit(address(this),REUSD,reUsdAmount,0);
        (ok,ret) = SY_TOKEN.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),YT_TOKEN,syMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"SY transfer to YT failed");
        uint256 pyMinted = IYieldTokenPTReUSD(YT_TOKEN).mintPY(address(this),address(this));
        (ok,ret) = PT_REUSD.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),PENDLE_MARKET,pyMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"PT transfer to Pendle market failed");
        (bool ptSwapOk,) = PENDLE_MARKET.call(
            abi.encodeWithSelector(IPendleMarketPTReUSD.swapExactPtForSy.selector,address(this),pyMinted,bytes(""))
        );
        if (!ptSwapOk) {
            (,,uint96 failedSpot,,,) = _readPendleStorage();
            TokenizationSnapshot memory failedSnapshot = TokenizationSnapshot(
                reUsdAmount,0,IERC20PTReUSD(SY_TOKEN).balanceOf(address(this)),pyMinted,failedSpot,
                IOraclePTReUSD(ORACLE).price(),false
            );
            revert TokenizationAttackSnapshot(failedSnapshot);
        }
        (ok,ret) = YT_TOKEN.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),PENDLE_ROUTER,pyMinted));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"YT router approval failed");
        PendleFillOrderPTReUSD[] memory emptyNormal = new PendleFillOrderPTReUSD[](0);
        PendleFillOrderPTReUSD[] memory emptyFlash = new PendleFillOrderPTReUSD[](0);
        PendleLimitDataPTReUSD memory limit = PendleLimitDataPTReUSD(
            PENDLE_LIMIT_ROUTER,0,emptyNormal,emptyFlash,bytes("")
        );
        (bool routerOk,bytes memory routerRet) = PENDLE_ROUTER.call(
            abi.encodeWithSelector(
                IPendleRouterPTReUSD.swapExactYtForSy.selector,
                address(this),PENDLE_MARKET,pyMinted,0,limit
            )
        );
        uint256 syBalance = IERC20PTReUSD(SY_TOKEN).balanceOf(address(this));
        uint256 reUsdReturned;
        if (routerOk) {
            reUsdReturned = ISYPTReUSD(SY_TOKEN).redeem(address(this),syBalance,REUSD,0,false);
        }
        (,,uint96 spotAfter,,,) = _readPendleStorage();
        uint256 oracleAfter = IOraclePTReUSD(ORACLE).price();
        probeReUsdReturned = reUsdReturned;
        probeSyOut = syBalance;
        probePyMinted = pyMinted;
        probeSpotLnRate = spotAfter;
        probeOraclePrice = oracleAfter;
        probeRouterSucceeded = routerOk;
        if (!routerOk || reUsdReturned < reUsdAmount) {
            TokenizationSnapshot memory snapshot = TokenizationSnapshot(
                reUsdAmount,reUsdReturned,syBalance,pyMinted,spotAfter,oracleAfter,routerOk
            );
            revert TokenizationAttackSnapshot(snapshot);
        }
        (ok,ret) = REUSD.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),MORPHO,reUsdAmount));
        require(ok && (ret.length == 0 || (ret.length >= 32 && abi.decode(ret,(bool)))),"reUSD Morpho repayment approval failed");
        routerRet;
    }

    function _checkOjoDependencies() internal {
        IOjoPTFeedReUSD ojo = IOjoPTFeedReUSD(0xCC84c47214fa4e0945B1C467DcB6B0B144F5e329);
        address feed1 = ojo.FEED_1();
        address feed2 = ojo.FEED_2();
        require(feed1 != address(0) && feed2 != address(0), "Ojo dependency address is zero");
        require(ojo.STALENESS_THRESHOLD() == 24 hours, "unexpected Ojo staleness threshold");
        _emitFeed(feed1);
        _emitFeed(feed2);
        (,int256 answer1,,,) = IAggregatorPTReUSD(feed1).latestRoundData();
        (,int256 answer2,,,) = IAggregatorPTReUSD(feed2).latestRoundData();
        (,int256 wrapperAnswer,,,) = ojo.latestRoundData();
        address active = ojo.getActiveOracle();
        require(active == (answer1 <= answer2 ? feed1 : feed2), "Ojo active feed mismatch");
        require(wrapperAnswer == (answer1 <= answer2 ? answer1 : answer2), "Ojo minimum-price selection mismatch");
        emit OjoDependencySnapshot(feed1,feed2,active, ojo.STALENESS_THRESHOLD(),answer1,answer2,wrapperAnswer);
    }

    function _emitFeed(address feed) internal {
        IAggregatorPTReUSD agg = IAggregatorPTReUSD(feed);
        (uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound) = agg.latestRoundData();
        require(answer > 0, "feed answer is not positive");
        bool missing = updatedAt == 0;
        bool future = updatedAt > block.timestamp;
        uint256 age = (missing || future) ? type(uint256).max : block.timestamp-updatedAt;
        emit OracleFeedSnapshot(feed,agg.decimals(),roundId,answer,startedAt,updatedAt,answeredInRound,block.timestamp,age,missing,future);
        (bool metaOk,bytes memory metaData) = feed.staticcall(abi.encodeWithSignature("description()"));
        string memory feedDescription = "";
        if (metaOk && metaData.length >= 64) feedDescription = abi.decode(metaData,(string));
        emit FeedMeta(feed,metaOk,feedDescription);
    }

    function testReUSDFlashloanPTYTSellRouteEconomics() public {
        _probeReUSDRoute(100_000e18);
        _probeReUSDRoute(500_000e18);
        _probeReUSDRoute(1_000_000e18);
        _probeReUSDRoute(2_000_000e18);
        _probeReUSDRoute(3_000_000e18);
        _probeReUSDRoute(3_500_000e18);
        _probeReUSDRoute(4_000_000e18);
        _probeReUSDRoute(4_500_000e18);
        _probeReUSDRoute(5_000_000e18);
    }

    function _probeReUSDRoute(uint256 amount) internal {
        probeOraclePrice = IOraclePTReUSD(ORACLE).price();
        (,,probeSpotLnRate,,,) = _readPendleStorage();
        (bool ok,bytes memory result) = address(this).call(
            abi.encodeWithSelector(this.probeReUSDSellPY.selector,amount)
        );
        require(!ok,"diagnostic probe should roll back");
        require(result.length == 228,"unexpected tokenization snapshot payload");
        bytes4 selector;
        assembly { selector := mload(add(result,32)) }
        require(selector == TokenizationAttackSnapshot.selector,"unexpected tokenization snapshot selector");
        bytes memory payload = new bytes(224);
        assembly {
            let src := add(result,36)
            let dst := add(payload,32)
            for { let i := 0 } lt(i,224) { i := add(i,32) } {
                mstore(add(dst,i),mload(add(src,i)))
            }
        }
        TokenizationSnapshot memory snap = abi.decode(payload,(TokenizationSnapshot));
        require(snap.flashloanAmount == amount,"snapshot amount mismatch");
        emit ReUSDPTYTRouteResult(snap.flashloanAmount,snap.returnedAmount,snap.syOut,snap.pyMinted,snap.routerSucceeded);
        emit ReUSDPTYTRouteOracle(probeSpotLnRate,snap.spotAfter,probeOraclePrice,snap.oracleAfter);
    }

    function probeReUSDSellPY(uint256 amount) external {
        require(msg.sender == address(this),"self-call only");
        expectedFlashLoanToken = REUSD;
        IMorphoPTReUSD(MORPHO).flashLoan(REUSD,amount,abi.encode(uint8(3)));
        TokenizationSnapshot memory snapshot = TokenizationSnapshot(
            amount,probeReUsdReturned,probeSyOut,probePyMinted,probeSpotLnRate,probeOraclePrice,probeRouterSucceeded
        );
        revert TokenizationAttackSnapshot(snapshot);
    }

    function testReUSDFlashLoanSYMintPYRoundTrip() public {
        uint256 amount = 100_000e18;
        uint256 lenderBefore = IERC20PTReUSD(REUSD).balanceOf(MORPHO);
        uint256 borrowerBefore = IERC20PTReUSD(REUSD).balanceOf(address(this));
        expectedFlashLoanToken = REUSD;
        IMorphoPTReUSD(MORPHO).flashLoan(REUSD,amount,abi.encode(uint8(2)));
        uint256 lenderAfter = IERC20PTReUSD(REUSD).balanceOf(MORPHO);
        uint256 borrowerAfter = IERC20PTReUSD(REUSD).balanceOf(address(this));
        require(lenderAfter == lenderBefore,"reUSD lender balance not restored");
        require(borrowerAfter == borrowerBefore,"reUSD borrower balance not restored");
        expectedFlashLoanToken = address(0);
    }

    function testMorphoUSDTFlashLoanCanBeRepaidAtomically() public {
        uint256 amount = 1_000e6;
        uint256 lenderBefore = IERC20PTReUSD(USDT).balanceOf(MORPHO);
        require(lenderBefore >= amount, "Morpho USDT inventory too small");
        uint256 borrowerBefore = IERC20PTReUSD(USDT).balanceOf(address(this));
        IMorphoPTReUSD(MORPHO).flashLoan(USDT,amount,bytes(""));
        uint256 lenderAfter = IERC20PTReUSD(USDT).balanceOf(MORPHO);
        uint256 borrowerAfter = IERC20PTReUSD(USDT).balanceOf(address(this));
        require(callbackCount == 1, "flashloan callback not observed");
        require(lenderAfter == lenderBefore, "flashloan lender balance not restored");
        require(borrowerAfter == borrowerBefore, "borrower retained flashloan funds");
        emit FlashLoanRepaid(amount,lenderBefore,lenderAfter);
    }

    function onMorphoFlashLoan(uint256 assets,bytes calldata data) external {
        require(msg.sender == MORPHO, "unauthorized callback");
        callbackCount++;
        if (data.length != 0 && abi.decode(data,(uint8)) == 1) {
            IPendleMarketPTReUSD(PENDLE_MARKET).swapExactPtForSy(address(this),assets,bytes("spot-probe"));
            (,,uint96 spotLnRate,,,) = _readPendleStorage();
            revert OracleSnapshot(IOraclePTReUSD(ORACLE).price(),spotLnRate);
        }
        if (data.length != 0 && abi.decode(data,(uint8)) == 2) {
            _tokenizeAndRedeemReUSD(assets);
        }
        if (data.length != 0 && abi.decode(data,(uint8)) == 3) {
            _tokenizeSellPTAndYT(assets);
            return;
        }
        address token = expectedFlashLoanToken == address(0) ? USDT : expectedFlashLoanToken;
        (bool ok,bytes memory result) = token.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),MORPHO,assets));
        require(ok, "flashloan approval call failed");
        require(result.length == 0 || (result.length >= 32 && abi.decode(result,(bool))), "flashloan approval rejected");
    }

    function swapCallback(int256 ptToAccount,int256,bytes calldata) external {
        require(msg.sender == PENDLE_MARKET,"unauthorized Pendle callback");
        if (ptToAccount < 0) {
            uint256 amount = uint256(-ptToAccount);
            (bool ok,bytes memory result) = PT_REUSD.call(
                abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),PENDLE_MARKET,amount)
            );
            require(ok && (result.length == 0 || (result.length >= 32 && abi.decode(result,(bool)))),"PT transfer failed");
        }
    }

    function _readPendleStorage() internal view returns (int128,int128,uint96,uint16,uint16,uint16) {
        return IPendleMarketPTReUSD(PENDLE_MARKET)._storage();
    }
}
