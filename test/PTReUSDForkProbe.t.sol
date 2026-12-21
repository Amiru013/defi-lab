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
    address constant FEED_A = 0xCC84c47214fa4e0945B1C467DcB6B0B144F5e329;
    address constant FEED_B = 0xfaE81a758CdcaB6Ca2F4C61A691f4B124892781C;
    address constant PENDLE_MARKET = 0x081e16e607D66C87066Ec56aa82dc98844BCB411;
    address constant SY_TOKEN = 0xE57Ba57c2392C89cbf04eA24a53308daD964AE1E;
    address constant PY_INDEX = 0x953eF92d2FbFdB204f3004Ed6E45a7a45e63b58D;
    bytes32 constant MARKET_ID = 0xcafdf03ed1f5eeb2cce2107dd0ba55faa56b86757b8b4737dccc3b0734acf7ec;
    uint256 constant LLTV = 0.915e18;
    uint256 internal callbackCount;

    event ForkMarketSnapshot(uint256 indexed blockNumber,address loanToken,address collateralToken,address oracle,uint256 lltv,uint256 oraclePrice,uint256 supplyAssets,uint256 borrowAssets,uint256 lastUpdate,uint256 morphoUsdtBalance);
    event OracleFeedSnapshot(address indexed feed,uint8 decimals,uint80 roundId,int256 answer,uint256 startedAt,uint256 updatedAt,uint80 answeredInRound,uint256 blockTimestamp,uint256 ageSeconds,bool timestampMissing,bool timestampInFuture);
    event PendleInputSnapshot(uint256 expiry,uint256 exchangeRate,uint256 pyIndex,uint256 pyIndexUpdatedBlock,bool cacheSameBlock);
    event FlashLoanRepaid(uint256 amount,uint256 lenderBalanceBefore,uint256 lenderBalanceAfter);
    event OracleAndPendleSnapshot(uint256 oraclePriceBefore,uint256 oraclePriceAfter,uint256 syInput,uint256 ptOutput,uint256 spotDeltaBps,uint256 twap1hAvgLnRate);
    event PendleTwapSnapshot(uint32 secondsAgo,uint216 cumulativeNow,uint216 cumulativePast,uint256 avgLnRate);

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
        _emitFeed(FEED_A);
        _emitFeed(FEED_B);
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
        ago[1] = 3600;
        uint216[] memory cumulative = IPendleMarketPTReUSD(PENDLE_MARKET).observe(ago);
        require(cumulative.length == 2, "unexpected Pendle observation response");
        uint256 avgLnRate = (uint256(cumulative[0])-uint256(cumulative[1]))/3600;
        emit PendleTwapSnapshot(3600,cumulative[0],cumulative[1],avgLnRate);
    }

    // Sensitivity-only simulation: SY is test-funded to isolate whether a
    // Pendle spot trade can move the Morpho oracle in the same fork block.
    // This is NOT treated as an economically executable attack or profit test.
    function testPendleSpotTradeDoesNotDirectlyMoveMorphoOracle() public {
        uint256 beforePrice = IOraclePTReUSD(ORACLE).price();
        uint256 syAmount = 1_000_000e18;
        uint256 ptAmount = 100_000e18;
        vm.deal(SY_TOKEN,address(this),syAmount,true);
        uint256 syBefore = IERC20PTReUSD(SY_TOKEN).balanceOf(address(this));
        IPendleMarketPTReUSD(PENDLE_MARKET).swapSyForExactPt(address(this),ptAmount,bytes("probe"));
        uint256 syAfter = IERC20PTReUSD(SY_TOKEN).balanceOf(address(this));
        uint256 sySpent = syBefore-syAfter;
        uint256 afterPrice = IOraclePTReUSD(ORACLE).price();
        uint256 deltaBps = beforePrice == 0 ? 0 : (afterPrice > beforePrice ? (afterPrice-beforePrice)*10_000/beforePrice : (beforePrice-afterPrice)*10_000/beforePrice);
        emit OracleAndPendleSnapshot(beforePrice,afterPrice,sySpent,ptAmount,deltaBps,0);
        require(sySpent > 0, "Pendle swap did not consume SY");
        // Do not assert equality: an oracle could intentionally use a market
        // TWAP. The measured delta is the evidence; the report interprets it.
    }

    function swapCallback(int256,int256 syToAccount,bytes calldata) external {
        require(msg.sender == PENDLE_MARKET, "unauthorized Pendle callback");
        if (syToAccount < 0) {
            uint256 syOwed = uint256(-syToAccount);
            (bool ok,bytes memory result) = SY_TOKEN.call(abi.encodeWithSelector(bytes4(keccak256("transfer(address,uint256)")),PENDLE_MARKET,syOwed));
            require(ok && (result.length == 0 || (result.length >= 32 && abi.decode(result,(bool)))), "SY transfer failed");
        }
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
        (bool ok,bytes memory result) = USDT.call(abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")),MORPHO,assets));
        require(ok, "USDT approval call failed");
        require(result.length == 0 || (result.length >= 32 && abi.decode(result,(bool))), "USDT approval rejected");
    }
}
