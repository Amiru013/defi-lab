// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmPTReUSD {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
    function deal(address token,address to,uint256 amount,bool adjust) external;
}
interface IERC20PTReUSD {
    function balanceOf(address) external view returns (uint256);
    function decimals() external view returns (uint8);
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
    function swapSyForExactPt(address receiver,uint256 exactPtOut,bytes calldata data) external returns (uint256,uint256);
}
interface IPendleSwapCallbackPTReUSD {
    function swapCallback(int256 ptToAccount,int256 syToAccount,bytes calldata data) external;
}
interface ISYPTReUSD { function exchangeRate() external view returns (uint256); }
interface IPYIndexPTReUSD {
    function pyIndexStored() external view returns (uint256);
    function pyIndexLastUpdatedBlock() external view returns (uint256);
    function doCacheIndexSameBlock() external view returns (bool);
}

contract PTReUSDForkProbe {
    VmPTReUSD constant vm = VmPTReUSD(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant MORPHO = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
    address constant USDT = 0xdAC17F958D2ee523a2206206994597C13D831ec7;
    address constant PT_REUSD = 0x5fa2b8E778eefC416811cD13322faC6eB36f29E0;
    address constant ORACLE = 0x500c08C14004dc62934be8923db02B47bA07E27f;
    address constant PENDLE_MARKET = 0x081e16e607D66C87066Ec56aa82dc98844BCB411;
    address constant SY_TOKEN = 0xE57Ba57c2392C89cbf04eA24a53308daD964AE1E;
    address constant PY_INDEX = 0x953eF92d2FbFdB204f3004Ed6E45a7a45e63b58D;
    bytes32 constant MARKET_ID = 0xcafdf03ed1f5eeb2cce2107dd0ba55faa56b86757b8b4737dccc3b0734acf7ec;
    uint256 constant LLTV = 0.915e18;
    uint256 internal callbackCount;
    address internal expectedFlashLoanToken;

    event ForkMarketSnapshot(uint256 indexed blockNumber,address loanToken,address collateralToken,address oracle,uint256 lltv,uint256 oraclePrice,uint256 supplyAssets,uint256 borrowAssets,uint256 lastUpdate,uint256 morphoUsdtBalance);
    event OracleFeedSnapshot(address indexed feed,uint8 decimals,uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound,uint256 blockTimestamp,uint256 ageSeconds,bool timestampMissing,bool timestampInFuture);
    event PendleInputSnapshot(uint256 expiry,uint256 exchangeRate,uint256 pyIndex,uint256 pyIndexUpdatedBlock,bool cacheSameBlock);
    event FlashLoanRepaid(uint256 amount,uint256 lenderBalanceBefore,uint256 lenderBalanceAfter);
    event OracleAndPendleSnapshot(uint256 oraclePriceBefore,uint256 oraclePriceAfter,uint256 syInput,uint256 ptOutput,uint256 spotDeltaBps,uint256 twap1hAvgLnRate);
    event PendleTwapSnapshot(uint32 secondsAgo,uint216 cumulativeNow,uint216 cumulativePast,uint256 avgLnRate);
    event OjoDependencySnapshot(address feed1,address feed2,address activeOracle,uint256 stalenessThreshold,int256 answer1,int256 answer2,uint256 updatedAt1,uint256 updatedAt2,int256 wrapperAnswer,uint256 wrapperUpdatedAt);
    event FeedDescription(address indexed feed,string description,uint8 decimals,uint80 roundId,int256 answer,uint256 updatedAt,uint80 answeredInRound);
    event FlashLoanInventorySnapshot(address indexed token,uint256 lenderBalance,uint256 requestedAmount,bool attempted,bool repaid);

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
        IOjoPTFeedReUSD ojo = IOjoPTFeedReUSD(0xcc84c47214fa4e0945b1c467dcb6b0b144f5e329);
        address feed1 = ojo.FEED_1();
        address feed2 = ojo.FEED_2();
        require(feed1 != address(0) && feed2 != address(0), "Ojo dependency address is zero");
        _emitFeed(feed1);
        _emitFeed(feed2);
        (uint80 wrapperRound,int256 wrapperAnswer,,uint256 wrapperUpdated,uint80 wrapperAnswered) = ojo.latestRoundData();
        (uint80 r1,int256 a1,,uint256 u1,) = IAggregatorPTReUSD(feed1).latestRoundData();
        (uint80 r2,int256 a2,,uint256 u2,) = IAggregatorPTReUSD(feed2).latestRoundData();
        require(ojo.getActiveOracle() == (a1 <= a2 ? feed1 : feed2), "Ojo active feed mismatch");
        require(wrapperAnswer == (a1 <= a2 ? a1 : a2), "Ojo minimum-price selection mismatch");
        emit OjoDependencySnapshot(feed1,feed2,ojo.getActiveOracle(),ojo.STALENESS_THRESHOLD(),a1,a2,u1,u2,wrapperAnswer,wrapperUpdated);
        wrapperRound; wrapperAnswered; r1; r2;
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
    function testMorphoFlashLoanInventoryForPendleAssets() public {
        _tryFlashLoan(PT_REUSD,1_000e18);
        _tryFlashLoan(SY_TOKEN,1_000e18);
        _tryFlashLoan(USDT,100_000e6);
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

    function _emitFeed(address feed) internal {
        IAggregatorPTReUSD agg = IAggregatorPTReUSD(feed);
        (uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound) = agg.latestRoundData();
        require(answer > 0, "feed answer is not positive");
        bool missing = updatedAt == 0;
        bool future = updatedAt > block.timestamp;
        uint256 age = (missing || future) ? type(uint256).max : block.timestamp-updatedAt;
        emit OracleFeedSnapshot(feed,agg.decimals(),roundId,answer,startedAt,updatedAt,answeredInRound,block.timestamp,age,missing,future);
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

    function onMorphoFlashLoan(uint256 assets,bytes calldata) external {
        require(msg.sender == MORPHO, "unauthorized callback");
        callbackCount++;
        address token = expectedFlashLoanToken == address(0) ? USDT : expectedFlashLoanToken;
        (bool ok,bytes memory result) = token.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),MORPHO,assets));
        require(ok, "flashloan approval call failed");
        require(result.length == 0 || (result.length >= 32 && abi.decode(result,(bool))), "flashloan approval rejected");
    }
}
