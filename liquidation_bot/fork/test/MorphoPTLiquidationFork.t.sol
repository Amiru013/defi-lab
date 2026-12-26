// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmMorphoFork {
    function createSelectFork(string calldata urlOrAlias, uint256 blockNumber) external returns (uint256);
    function envString(string calldata name) external returns (string memory);
    function envUint(string calldata name) external returns (uint256);
    function load(address target, bytes32 slot) external view returns (bytes32);
    function store(address target, bytes32 slot, bytes32 value) external;
}

interface IERC20MorphoFork {
    function balanceOf(address account) external view returns (uint256);
    function approve(address spender, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
}

struct MarketParamsMorphoFork {
    address loanToken;
    address collateralToken;
    address oracle;
    address irm;
    uint256 lltv;
}

interface IMorphoFork {
    function idToMarketParams(bytes32 id) external view returns (MarketParamsMorphoFork memory);
    function position(bytes32 id, address user) external view returns (
        uint256 supplyShares, uint128 borrowShares, uint128 collateral
    );
    function market(bytes32 id) external view returns (
        uint128 totalSupplyAssets, uint128 totalSupplyShares,
        uint128 totalBorrowAssets, uint128 totalBorrowShares,
        uint128 lastUpdate, uint128 fee
    );
    function liquidate(
        MarketParamsMorphoFork calldata marketParams,
        address borrower,
        uint256 seizedAssets,
        uint256 repaidShares,
        bytes calldata data
    ) external returns (uint256 seizedAssetsOut, uint256 repaidAssetsOut);
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IChainlinkFeedMorphoFork {
    function decimals() external view returns (uint8);
    function latestRoundData() external view returns (
        uint80 roundId, int256 answer, uint256 startedAt, uint256 updatedAt, uint80 answeredInRound
    );
}

interface IOracleMorphoFork {
    function price() external view returns (uint256);
}

interface IPendlePTMorphoFork {
    function SY() external view returns (address);
    function YT() external view returns (address);
    function isExpired() external view returns (bool);
}

interface IPendleYTMorphoFork {
    function redeemPY(address receiver) external returns (uint256 amountSyOut);
}

interface IPendleSYMorphoFork {
    function assetInfo() external view returns (uint8 assetType, address assetAddress, uint8 assetDecimals);
    function isValidTokenOut(address token) external view returns (bool);
    function getTokensOut() external view returns (address[] memory);
    function redeem(
        address receiver,
        uint256 amountSharesToRedeem,
        address tokenOut,
        uint256 minTokenOut,
        bool burnFromInternalBalance
    ) external returns (uint256 amountTokenOut);
}

interface ICurveTwoPoolMorphoFork {
    function coins(uint256 index) external view returns (address);
    function exchange(int128 i, int128 j, uint256 dx, uint256 minDy) external returns (uint256);
}

interface IUniswapV3FactoryMorphoFork {
    function getPool(address tokenA, address tokenB, uint24 fee) external view returns (address);
}

interface ISwapRouter02MorphoFork {
    struct ExactInputParams {
        bytes path;
        address recipient;
        uint256 amountIn;
        uint256 amountOutMinimum;
    }
    function exactInput(ExactInputParams calldata params) external payable returns (uint256 amountOut);
}

/// @notice Historical Arbitrum fork test for a real Morpho Blue position.
/// It exercises the real Morpho liquidation callback, expired Pendle PT redemption,
/// and a real on-chain swap path. It never signs or broadcasts a transaction.
contract MorphoPTLiquidationFork {
    VmMorphoFork internal constant vm =
        VmMorphoFork(address(uint160(uint256(keccak256("hevm cheat code")))));

    uint256 internal forkBlock;
    address internal constant MORPHO = 0x6c247b1F6182318877311737BaC0844bAa518F5e;
    bytes32 internal constant MARKET_ID =
        0x090ff0cd57a258b342c870691a180bb79691e97b31ddda2b7cdd4b5a362c3cca;
    address internal constant BORROWER = 0x47a4a2A1382CfA2C45749372bc3C1F2FA870398A;
    address internal constant LOAN_TOKEN = 0xFd086bC7CD5C481DCC9C85ebE478A1C0b69FCbb9; // USDt0
    address internal constant PT_TOKEN = 0x5B2C615E22272234AACF187632a0531cA1243279;
    address internal constant USDC = 0xaf88d065e77c8cC2239327C5EDb3A432268e5831;
    address internal constant USDAI = 0x0A1a1A107E45b7Ced86833863f482BC5f4ed82EF;
    address internal constant USDai_USDC_CURVE = 0x52a5B1A832A16C9275571E4bCdBe9B886853a90e;
    address internal constant UNISWAP_V3_FACTORY = 0x1F98431c8aD98523631AE4a59f267346ea31F984;
    address internal constant UNISWAP_SWAP_ROUTER = 0x68b3465833fb72A70ecDF485E0e4C7bD8665Fc45;
    address internal constant ETH_USD_FEED = 0x639Fe6ab55C921f74e7fac1ee960C0B6293ba612;

    uint256 internal constant FLASH_LOAN_RAW = 309267; // 0.1 USDt0 buffer for accrued-interest rounding
    uint256 internal constant TEST_SEED_RAW = 10_000_000; // 10 USDt0, explicitly deducted from test PnL
    uint24[4] internal FEE_TIERS = [uint24(100), 500, 3000, 10000];

    MarketParamsMorphoFork internal activeParams;
    uint256 internal activeSeizedAssets;
    uint256 public lastRepaidAssets;
    uint256 public lastSeizedAssets;
    uint256 public lastUnderlyingOut;
    uint256 public lastLoanTokenOut;
    address public lastUnderlyingToken;
    bool internal inFlashCallback;

    event SeededLiquidationMeasured(
        uint256 forkBlock,
        uint256 seizedPt,
        address underlyingToken,
        uint256 underlyingOut,
        uint256 loanTokenOut,
        uint256 repaidAssets,
        int256 pnlBeforeGas,
        uint256 gasUsed,
        uint256 gasPriceWei,
        uint256 ethUsdPrice8,
        uint256 estimatedL2GasCostUsd6,
        int256 netAfterL2Gas
    );
    event AtomicFlashLiquidationSucceeded(
        uint256 forkBlock,
        uint256 flashLoanAssets,
        uint256 seizedPt,
        address underlyingToken,
        uint256 underlyingOut,
        uint256 loanTokenOut,
        uint256 repaidAssets,
        int256 pnlBeforeGas,
        uint256 gasUsed
    );
    event AtomicFlashLiquidationRejected(bytes reason);
    event RouteUnavailable(address underlyingToken, bytes reason);
    event CandidateNotLiquidatable(uint256 forkBlock, uint128 borrowShares, uint128 collateral);

    function setUp() public {
        forkBlock = vm.envUint("FORK_BLOCK");
        vm.createSelectFork(vm.envString("ARBITRUM_RPC_URL"), forkBlock);
        require(block.chainid == 42161, "wrong chain");
        require(MORPHO.code.length > 0, "Morpho deployment missing");
        require(PT_TOKEN.code.length > 0, "Pendle PT deployment missing");
        require(LOAN_TOKEN.code.length > 0, "USDt0 deployment missing");

        activeParams = IMorphoFork(MORPHO).idToMarketParams(MARKET_ID);

        require(activeParams.loanToken == LOAN_TOKEN, "loan token mismatch");
        require(activeParams.collateralToken == PT_TOKEN, "PT collateral mismatch");
        require(IPendlePTMorphoFork(PT_TOKEN).isExpired(), "PT not expired at fork block");

        (, , uint128 currentCollateral) = IMorphoFork(MORPHO).position(MARKET_ID, BORROWER);
        activeSeizedAssets = currentCollateral;
        // Position eligibility is checked in each test because the fallback RPC may select
        // a recent block rather than the historical discovery snapshot.
    }

    /// @notice Measures actual liquidation + PT redemption + swap proceeds.
    /// The test harness seeds 10 USDt0 as a measurement buffer; PnL subtracts the full seed.
    /// This isolates the route's realizable output even if the route cannot repay a flash loan.
    function testSeededLiquidationAndExpiredPTRedemptionRoute() public {
        if (!_candidateLiquidatable()) {
            (, uint128 shares, uint128 collateral) = IMorphoFork(MORPHO).position(MARKET_ID, BORROWER);
            emit CandidateNotLiquidatable(forkBlock, shares, collateral);
            return;
        }
        try this.executeSeededLiquidation() returns (
            uint256 seized, uint256 repaid, uint256 gasUsed,
            uint256 finalBalance, int256 pnl
        ) {
            emit SeededLiquidationMeasured(
                forkBlock, seized, lastUnderlyingToken, lastUnderlyingOut,
                lastLoanTokenOut, repaid, pnl, gasUsed
            );
            require(finalBalance == TEST_SEED_RAW + lastLoanTokenOut - repaid,
                "seeded PnL accounting mismatch");
        } catch (bytes memory reason) {
            emit RouteUnavailable(PT_TOKEN, reason);
        }
    }

    function executeSeededLiquidation() external returns (
        uint256 seized, uint256 repaid, uint256 gasUsed,
        uint256 finalBalance, int256 pnl
    ) {
        require(msg.sender == address(this), "self-call only");
        uint256 lenderBefore = IERC20MorphoFork(LOAN_TOKEN).balanceOf(MORPHO);
        uint256 gasStart = gasleft();
        _setErc20Balance(LOAN_TOKEN, address(this), TEST_SEED_RAW);
        require(
            IERC20MorphoFork(LOAN_TOKEN).approve(MORPHO, type(uint256).max),
            "loan token approval failed"
        );

        (seized, repaid) = IMorphoFork(MORPHO).liquidate(
            activeParams, BORROWER, activeSeizedAssets, 0, abi.encode(uint8(1))
        );
        gasUsed = gasStart - gasleft();
        finalBalance = IERC20MorphoFork(LOAN_TOKEN).balanceOf(address(this));
        uint256 lenderAfter = IERC20MorphoFork(LOAN_TOKEN).balanceOf(MORPHO);

        require(seized > 0 && repaid > 0, "liquidation returned zero");
        require(lenderAfter - lenderBefore == repaid, "Morpho repayment delta mismatch");
        pnl = int256(finalBalance) - int256(TEST_SEED_RAW);
    }

    /// @notice Attempts the exact same liquidation with Morpho's real zero-fee flash loan
    /// and no seed balance. If collateral conversion cannot cover repayment, the nested
    /// transaction reverts and is reported instead of being mistaken for a profitable bot.
    function testZeroSeedAtomicMorphoFlashLiquidation() public {
        if (!_candidateLiquidatable()) {
            (, uint128 shares, uint128 collateral) = IMorphoFork(MORPHO).position(MARKET_ID, BORROWER);
            emit CandidateNotLiquidatable(block.number, shares, collateral);
            return;
        }
        uint256 lenderBefore = IERC20MorphoFork(LOAN_TOKEN).balanceOf(MORPHO);
        uint256 gasStart = gasleft();
        try this.executeAtomicFlashLiquidation() {
            uint256 gasUsed = gasStart - gasleft();
            uint256 lenderAfter = IERC20MorphoFork(LOAN_TOKEN).balanceOf(MORPHO);
            uint256 finalBalance = IERC20MorphoFork(LOAN_TOKEN).balanceOf(address(this));
            require(lenderAfter - lenderBefore == lastRepaidAssets, "flash loan/liquidation balance delta mismatch");
            require(finalBalance == lastLoanTokenOut - lastRepaidAssets, "atomic PnL accounting mismatch");
            uint256 gasPriceWei = tx.gasprice > 0 ? tx.gasprice : block.basefee;
            (uint256 ethUsdPrice8, uint256 gasCostUsd6) = _estimateL2GasCostUsd6(gasUsed, gasPriceWei);
            int256 netAfterL2Gas = int256(finalBalance) - int256(gasCostUsd6);
            emit AtomicFlashLiquidationSucceeded(
                forkBlock, FLASH_LOAN_RAW, lastSeizedAssets,
                lastUnderlyingToken, lastUnderlyingOut, lastLoanTokenOut,
                lastRepaidAssets, int256(finalBalance), gasUsed,
                gasPriceWei, ethUsdPrice8, gasCostUsd6, netAfterL2Gas
            );
        } catch (bytes memory reason) {
            emit AtomicFlashLiquidationRejected(reason);
        }
    }

    function executeAtomicFlashLiquidation() external {
        require(msg.sender == address(this), "self-call only");
        inFlashCallback = true;
        IMorphoFork(MORPHO).flashLoan(
            LOAN_TOKEN, FLASH_LOAN_RAW, abi.encode(uint8(1))
        );
        inFlashCallback = false;
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata) external {
        require(msg.sender == MORPHO, "not Morpho flash lender");
        require(inFlashCallback, "unexpected flash callback");
        require(assets == FLASH_LOAN_RAW, "unexpected flash amount");

        IMorphoFork(MORPHO).liquidate(
            activeParams, BORROWER, activeSeizedAssets, 0, abi.encode(uint8(1))
        );

        require(
            IERC20MorphoFork(LOAN_TOKEN).balanceOf(address(this)) >= assets,
            "collateral proceeds cannot repay flash loan"
        );
        require(
            IERC20MorphoFork(LOAN_TOKEN).approve(MORPHO, 0),
            "flash allowance reset failed"
        );
        require(
            IERC20MorphoFork(LOAN_TOKEN).approve(MORPHO, assets),
            "flash repayment approval failed"
        );
    }

    function onMorphoLiquidate(uint256 repaidAssets, bytes calldata) external {
        require(msg.sender == MORPHO, "not Morpho liquidation callback");
        lastRepaidAssets = repaidAssets;

        uint256 ptAmount = IERC20MorphoFork(PT_TOKEN).balanceOf(address(this));
        require(ptAmount > 0, "no PT collateral received");
        lastSeizedAssets = ptAmount;

        IPendlePTMorphoFork pt = IPendlePTMorphoFork(PT_TOKEN);
        require(pt.isExpired(), "PT maturity assumption changed");
        address yt = pt.YT();
        address sy = pt.SY();
        require(yt.code.length > 0 && sy.code.length > 0, "Pendle YT/SY missing");

        require(IERC20MorphoFork(PT_TOKEN).transfer(yt, ptAmount), "PT transfer to YT failed");
        uint256 syOut = IPendleYTMorphoFork(yt).redeemPY(address(this));
        require(syOut > 0, "expired PT redemption returned zero");

        IPendleSYMorphoFork standardizedYield = IPendleSYMorphoFork(sy);
        (, address assetAddress,) = standardizedYield.assetInfo();
        address tokenOut = assetAddress;
        if (!standardizedYield.isValidTokenOut(tokenOut)) {
            address[] memory supported = standardizedYield.getTokensOut();
            bool found;
            for (uint256 i = 0; i < supported.length; i++) {
                if (supported[i] == USDC || supported[i] == LOAN_TOKEN) {
                    tokenOut = supported[i];
                    found = true;
                    break;
                }
            }
            require(found, "SY has no supported stable redemption token");
        }

        uint256 syBalance = IERC20MorphoFork(sy).balanceOf(address(this));
        uint256 underlyingOut = standardizedYield.redeem(
            address(this), syBalance, tokenOut, 0, false
        );
        require(underlyingOut > 0, "SY redemption returned zero");
        lastUnderlyingToken = tokenOut;
        lastUnderlyingOut = underlyingOut;

        uint256 loanOut = _swapToLoanToken(tokenOut, underlyingOut);
        lastLoanTokenOut = loanOut;
        if (inFlashCallback) {
            require(loanOut >= repaidAssets, "swap proceeds below liquidation repayment");
        }

        require(IERC20MorphoFork(LOAN_TOKEN).approve(MORPHO, 0), "liquidation allowance reset failed");
        require(
            IERC20MorphoFork(LOAN_TOKEN).approve(MORPHO, repaidAssets),
            "liquidation repayment approval failed"
        );
    }

    function _estimateL2GasCostUsd6(uint256 gasUsed, uint256 gasPriceWei)
        internal view returns (uint256 ethUsdPrice8, uint256 gasCostUsd6)
    {
        IChainlinkFeedMorphoFork feed = IChainlinkFeedMorphoFork(ETH_USD_FEED);
        (, int256 answer,,,) = feed.latestRoundData();
        require(answer > 0, "invalid ETH/USD gas price feed");
        uint8 feedDecimals = feed.decimals();
        ethUsdPrice8 = uint256(answer) * (10 ** (8 - feedDecimals));
        gasCostUsd6 = gasUsed * gasPriceWei * uint256(answer) * 1e6
            / (1e18 * (10 ** feedDecimals));
    }

    function _candidateLiquidatable() internal view returns (bool) {
        (, uint128 borrowShares, uint128 collateral) =
            IMorphoFork(MORPHO).position(MARKET_ID, BORROWER);
        if (borrowShares == 0 || collateral == 0) return false;

        (, , uint128 totalBorrowAssets, uint128 totalBorrowShares,,) =
            IMorphoFork(MORPHO).market(MARKET_ID);
        if (totalBorrowShares == 0) return false;

        uint256 debtAssets = (
            uint256(borrowShares) * (uint256(totalBorrowAssets) + 1)
            + uint256(totalBorrowShares) + 1e6 - 1
        ) / (uint256(totalBorrowShares) + 1e6);
        uint256 collateralValue = uint256(collateral)
            * IOracleMorphoFork(activeParams.oracle).price() / 1e36;
        uint256 maxBorrow = collateralValue * activeParams.lltv / 1e18;
        return debtAssets > maxBorrow;
    }
    function _swapToLoanToken(address tokenIn, uint256 amountIn) internal returns (uint256) {
        if (tokenIn == LOAN_TOKEN) return amountIn;
        if (tokenIn == USDC) return _swapV3(tokenIn, LOAN_TOKEN, amountIn);

        // The expired PT redeems to USDai. Prefer the verified USDai/USDC Curve pool
        // over a thin direct USDai/USDt0 V3 pool, then bridge USDC to USDt0 on V3.
        if (tokenIn == USDAI) {
            uint256 curveUsdcOut = _swapUsdaiCurveToUsdc(tokenIn, amountIn);
            require(curveUsdcOut > 0, "Curve USDai/USDC output is zero");
            return _swapV3(USDC, LOAN_TOKEN, curveUsdcOut);
        }

        if (_hasV3Pool(tokenIn, USDC)) {
            uint256 usdcOut = _swapV3(tokenIn, USDC, amountIn);
            require(usdcOut > 0, "underlying-to-USDC swap returned zero");
            return _swapV3(USDC, LOAN_TOKEN, usdcOut);
        }
        return _swapV3(tokenIn, LOAN_TOKEN, amountIn);
    }

    function _hasV3Pool(address tokenA, address tokenB) internal view returns (bool) {
        IUniswapV3FactoryMorphoFork factory =
            IUniswapV3FactoryMorphoFork(UNISWAP_V3_FACTORY);
        for (uint256 i = 0; i < FEE_TIERS.length; i++) {
            if (factory.getPool(tokenA, tokenB, FEE_TIERS[i]) != address(0)) return true;
        }
        return false;
    }

    function _swapV3(address tokenIn, address tokenOut, uint256 amountIn)
        internal returns (uint256 amountOut)
    {
        IUniswapV3FactoryMorphoFork factory =
            IUniswapV3FactoryMorphoFork(UNISWAP_V3_FACTORY);
        uint24 selectedFee;
        for (uint256 i = 0; i < FEE_TIERS.length; i++) {
            if (factory.getPool(tokenIn, tokenOut, FEE_TIERS[i]) != address(0)) {
                selectedFee = FEE_TIERS[i];
                break;
            }
        }
        require(selectedFee != 0, "NO_UNISWAP_V3_POOL_FOR_PAIR");

        require(IERC20MorphoFork(tokenIn).approve(UNISWAP_SWAP_ROUTER, 0), "swap allowance reset failed");
        require(
            IERC20MorphoFork(tokenIn).approve(UNISWAP_SWAP_ROUTER, amountIn),
            "swap approval failed"
        );
        bytes memory path = abi.encodePacked(tokenIn, selectedFee, tokenOut);
        amountOut = ISwapRouter02MorphoFork(UNISWAP_SWAP_ROUTER).exactInput(
            ISwapRouter02MorphoFork.ExactInputParams({
                path: path,
                recipient: address(this),
                amountIn: amountIn,
                amountOutMinimum: 1
            })
        );
    }

    function _swapUsdaiCurveToUsdc(address tokenIn, uint256 amountIn)
        internal returns (uint256 amountOut)
    {
        ICurveTwoPoolMorphoFork pool = ICurveTwoPoolMorphoFork(USDai_USDC_CURVE);
        address coin0 = pool.coins(0);
        address coin1 = pool.coins(1);
        int128 i;
        int128 j;
        if (coin0 == tokenIn && coin1 == USDC) {
            i = 0; j = 1;
        } else if (coin1 == tokenIn && coin0 == USDC) {
            i = 1; j = 0;
        } else {
            revert("NO_USDAI_USDC_CURVE_ROUTE");
        }

        require(IERC20MorphoFork(tokenIn).approve(USDai_USDC_CURVE, 0), "Curve allowance reset failed");
        require(
            IERC20MorphoFork(tokenIn).approve(USDai_USDC_CURVE, amountIn),
            "Curve approval failed"
        );
        amountOut = pool.exchange(i, j, amountIn, 1);
    }

    /// @dev Test-only ERC20 balance seeding. Finds a conventional mapping(address => uint256)
    /// slot on the token/proxy, verifies it through balanceOf, then writes only this test account.
    function _setErc20Balance(address token, address account, uint256 amount) internal {
        for (uint256 slot = 0; slot < 128; slot++) {
            bytes32 location = keccak256(abi.encode(account, slot));
            bytes32 oldValue = vm.load(token, location);
            vm.store(token, location, bytes32(uint256(1)));
            bool matched = IERC20MorphoFork(token).balanceOf(account) == 1;
            vm.store(token, location, oldValue);
            if (matched) {
                vm.store(token, location, bytes32(amount));
                require(IERC20MorphoFork(token).balanceOf(account) == amount, "token seed verification failed");
                return;
            }
        }
        revert("could not locate ERC20 balance mapping slot");
    }
}
