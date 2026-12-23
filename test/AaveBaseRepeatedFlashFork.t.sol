// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

import "forge-std/Test.sol";

interface IERC20Minimal {
    function balanceOf(address) external view returns (uint256);
    function approve(address, uint256) external returns (bool);
}

interface IAaveV3Pool {
    function supply(address asset, uint256 amount, address onBehalfOf, uint16 referralCode) external;
    function borrow(address asset, uint256 amount, uint256 interestRateMode, uint16 referralCode, address onBehalfOf) external;
    function flashLoan(
        address receiverAddress,
        address[] calldata assets,
        uint256[] calldata amounts,
        uint256[] calldata interestRateModes,
        address onBehalfOf,
        bytes calldata params,
        uint16 referralCode
    ) external;
    function getUserAccountData(address user) external view returns (
        uint256 totalCollateralBase,
        uint256 totalDebtBase,
        uint256 availableBorrowsBase,
        uint256 currentLiquidationThreshold,
        uint256 ltv,
        uint256 healthFactor
    );
    function flashLoanSimple(address receiverAddress, address asset, uint256 amount, bytes calldata params, uint16 referralCode) external;
}

interface IFlashLoanSimpleReceiver {
    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata params) external returns (bool);
}

interface IFlashLoanReceiver {
    function executeOperation(
        address[] calldata assets,
        uint256[] calldata amounts,
        uint256[] calldata premiums,
        address initiator,
        bytes calldata params
    ) external returns (bool);
}

contract RepeatedFlashReceiver is IFlashLoanSimpleReceiver {
    address public immutable pool;
    constructor(address pool_) { pool = pool_; }

    function executeOperation(address asset, uint256 amount, uint256 premium, address, bytes calldata) external returns (bool) {
        require(msg.sender == pool, "only pool");
        require(IERC20Minimal(asset).approve(pool, amount + premium), "approve failed");
        return true;
    }
}

contract SelfCollateralizingDebtReceiver is IFlashLoanReceiver {
    IAaveV3Pool public immutable pool;

    constructor(address pool_) { pool = IAaveV3Pool(pool_); }

    function attempt(address asset, uint256 amount) external {
        address[] memory assets = new address[](1);
        assets[0] = asset;
        uint256[] memory amounts = new uint256[](1);
        amounts[0] = amount;
        uint256[] memory modes = new uint256[](1);
        modes[0] = 2; // variable-rate debt
        pool.flashLoan(address(this), assets, amounts, modes, address(this), "", 0);
    }

    function executeOperation(
        address[] calldata assets,
        uint256[] calldata amounts,
        uint256[] calldata,
        address initiator,
        bytes calldata
    ) external returns (bool) {
        require(msg.sender == address(pool), "only pool");
        require(initiator == address(this), "unexpected initiator");
        require(IERC20Minimal(assets[0]).approve(address(pool), amounts[0]), "approve failed");
        // Deliberately test the questioned pattern: collateralize the borrowed
        // asset, then ask Aave to convert the same flash amount into variable debt.
        pool.supply(assets[0], amounts[0], address(this), 0);
        return true;
    }
}

contract NestedFlashReceiver is IFlashLoanSimpleReceiver {
    IAaveV3Pool public immutable pool;
    bool public attemptedNested;
    bool public nestedSucceeded;

    constructor(address pool_) { pool = IAaveV3Pool(pool_); }

    function start(address asset, uint256 amount) external {
        pool.flashLoanSimple(address(this), asset, amount, "", 0);
    }

    function executeOperation(address asset, uint256 amount, uint256 premium, address, bytes calldata) external returns (bool) {
        require(msg.sender == address(pool), "only pool");
        if (!attemptedNested) {
            attemptedNested = true;
            (nestedSucceeded,) = address(pool).call(
                abi.encodeCall(pool.flashLoanSimple, (address(this), asset, 0.05 ether, bytes(""), uint16(0)))
            );
        }
        require(IERC20Minimal(asset).approve(address(pool), amount + premium), "approve failed");
        return true;
    }
}


contract CircularNestedUsdcReceiver is IFlashLoanSimpleReceiver {
    IAaveV3Pool public immutable pool;
    bool public innerCompleted;
    bool public nestedStarted;

    constructor(address pool_) { pool = IAaveV3Pool(pool_); }

    function start(address asset, uint256 amount) external {
        pool.flashLoanSimple(address(this), asset, amount, "", 0);
    }

    function executeOperation(address asset, uint256 amount, uint256 premium, address, bytes calldata) external returns (bool) {
        require(msg.sender == address(pool), "only pool");
        if (!nestedStarted) {
            // Set the guard before the external call so the nested callback
            // settles itself instead of recursively requesting another loan.
            nestedStarted = true;
            pool.flashLoanSimple(address(this), asset, amount, "", 0);
            innerCompleted = true;
        }
        require(IERC20Minimal(asset).approve(address(pool), amount + premium), "approve failed");
        return true;
    }
}

contract HundredSequentialUsdcReceiver is IFlashLoanSimpleReceiver {
    IAaveV3Pool public immutable pool;
    uint256 public callbackCount;
    uint256 public totalPremium;

    constructor(address pool_) { pool = IAaveV3Pool(pool_); }

    function executeOperation(address asset, uint256 amount, uint256 premium, address, bytes calldata) external returns (bool) {
        require(msg.sender == address(pool), "only pool");
        callbackCount++;
        totalPremium += premium;
        require(IERC20Minimal(asset).approve(address(pool), amount + premium), "approve failed");
        return true;
    }
}

contract AaveBaseRepeatedFlashForkTest is Test {
    IAaveV3Pool internal constant POOL = IAaveV3Pool(0xA238Dd80C259a72e81d7e4664a9801593F98d1c5);
    address internal constant WETH = 0x4200000000000000000000000000000000000006;
    address internal constant USDC = 0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913;
    address internal constant AWETH = 0xD4a0e0b9149BCee3C920d2E00b5dE09138fd8bb7;

    function setUp() public {
        vm.createSelectFork(vm.envString("BASE_RPC_URL"));
    }


    function testHundredSequentialTenThousandUsdcFlashLoansInOneTransaction() public {
        HundredSequentialUsdcReceiver receiver = new HundredSequentialUsdcReceiver(address(POOL));
        // Seed only the premium buffer. Each 10,000 USDC principal is returned
        // before the next flashLoanSimple call begins.
        deal(USDC, address(receiver), 1_000e6);
        uint256 amount = 10_000e6;
        uint256 startingBalance = IERC20Minimal(USDC).balanceOf(address(receiver));

        for (uint256 i; i < 100; ++i) {
            POOL.flashLoanSimple(address(receiver), USDC, amount, "", 0);
        }

        assertEq(receiver.callbackCount(), 100, "not all 100 callbacks executed");
        assertGt(receiver.totalPremium(), 0, "expected non-zero aggregate premium");
        assertEq(
            startingBalance - IERC20Minimal(USDC).balanceOf(address(receiver)),
            receiver.totalPremium(),
            "only aggregate premiums should be consumed"
        );
    }

    function testNestedTenThousandUsdcLoanCannotRecyclePrincipalToRepayOuterLoan() public {
        CircularNestedUsdcReceiver receiver = new CircularNestedUsdcReceiver(address(POOL));
        // Deliberately no prefunded USDC: the only funds available are the
        // outer 10,000 USDC and the nested 10,000 USDC principals.
        uint256 amount = 10_000e6;
        uint256 poolBalanceBefore = IERC20Minimal(USDC).balanceOf(address(POOL));
        (bool success,) = address(receiver).call(
            abi.encodeCall(receiver.start, (USDC, amount))
        );

        assertFalse(success, "nested principal recycling unexpectedly repaid both loans");
        assertEq(IERC20Minimal(USDC).balanceOf(address(POOL)), poolBalanceBefore, "reverted transaction changed pool balance");
        assertEq(IERC20Minimal(USDC).balanceOf(address(receiver)), 0, "reverted transaction left receiver funds");
    }

    function testRepeatedSupplyDoesNotDoubleCountCollateral() public {
        uint256 unit = 1 ether;
        deal(WETH, address(this), 10 * unit);
        require(IERC20Minimal(WETH).approve(address(POOL), type(uint256).max), "approve failed");

        for (uint256 i; i < 10; ++i) {
            POOL.supply(WETH, unit, address(this), 0);
        }

        assertApproxEqAbs(IERC20Minimal(AWETH).balanceOf(address(this)), 10 * unit, 100, "aWETH rounding tolerance");
        (uint256 collateral, uint256 debt,,,, uint256 hf) = POOL.getUserAccountData(address(this));
        assertGt(collateral, 0, "collateral not recognized");
        assertEq(debt, 0, "unexpected debt");
        assertGt(hf, 1e18, "unexpected HF");
    }

    function testRepeatedBorrowConsumesCapacityMonotonically() public {
        deal(WETH, address(this), 20 ether);
        require(IERC20Minimal(WETH).approve(address(POOL), type(uint256).max), "approve failed");
        POOL.supply(WETH, 20 ether, address(this), 0);

        (, uint256 previousDebt,,,, uint256 initialHf) = POOL.getUserAccountData(address(this));
        assertEq(previousDebt, 0, "initial debt must be zero");
        assertGt(initialHf, 1e18, "initial HF");

        for (uint256 i; i < 5; ++i) {
            POOL.borrow(USDC, 1_000e6, 2, 0, address(this));
            (, uint256 currentDebt,,,, uint256 hf) = POOL.getUserAccountData(address(this));
            assertGt(currentDebt, previousDebt, "debt did not increase");
            assertGt(hf, 1e18, "HF must remain above liquidation threshold");
            previousDebt = currentDebt;
        }
    }

    function testMixedWethUsdcCollateralSupportsOrdinaryBorrow() public {
        deal(WETH, address(this), 20 ether);
        deal(USDC, address(this), 20_000e6);
        require(IERC20Minimal(WETH).approve(address(POOL), type(uint256).max), "WETH approve failed");
        require(IERC20Minimal(USDC).approve(address(POOL), type(uint256).max), "USDC approve failed");

        POOL.supply(WETH, 20 ether, address(this), 0);
        POOL.supply(USDC, 20_000e6, address(this), 0);

        POOL.borrow(USDC, 1_000e6, 2, 0, address(this));
        POOL.borrow(WETH, 0.1 ether, 2, 0, address(this));

        (uint256 collateral, uint256 debt, uint256 available) = _accountData();
        assertGt(collateral, 0, "mixed collateral missing");
        assertGt(debt, 0, "mixed debt missing");
        assertGt(available, 0, "borrow capacity unexpectedly exhausted");
        (,,,,, uint256 hf) = POOL.getUserAccountData(address(this));
        assertGt(hf, 1e18, "mixed position HF below one");
    }

    function _accountData() internal view returns (uint256 collateral, uint256 debt, uint256 available) {
        (collateral, debt, available,,,) = POOL.getUserAccountData(address(this));
    }

    function testNestedFlashLoanIsRejectedDuringCallback() public {
        NestedFlashReceiver receiver = new NestedFlashReceiver(address(POOL));
        deal(WETH, address(receiver), 1 ether);
        receiver.start(WETH, 0.1 ether);
        assertTrue(receiver.attemptedNested(), "nested attempt not made");
        assertTrue(receiver.nestedSucceeded(), "nested flash loan did not complete");
        assertLt(IERC20Minimal(WETH).balanceOf(address(receiver)), 1 ether, "nested and outer premiums were not charged");
    }

    function testRepeatedFlashLoanSimpleSettlesEachTime() public {
        RepeatedFlashReceiver receiver = new RepeatedFlashReceiver(address(POOL));
        // Prefund only the fee buffer; the principal is supplied by each flash.
        deal(WETH, address(receiver), 1 ether);

        uint256 amount = 0.1 ether;
        for (uint256 i; i < 5; ++i) {
            POOL.flashLoanSimple(address(receiver), WETH, amount, "", 0);
        }

        assertLt(IERC20Minimal(WETH).balanceOf(address(receiver)), 1 ether, "flash fees were not charged");
    }

    function testFlashLoanCollateralizedBySameAssetCannotBecomeDebt() public {
        SelfCollateralizingDebtReceiver receiver = new SelfCollateralizingDebtReceiver(address(POOL));

        // Repeat independent atomic attempts. Each must revert and leave no
        // collateral or debt behind; a reverted flash loan rolls back callback state.
        for (uint256 i; i < 3; ++i) {
            (bool success, bytes memory reason) = address(receiver).call(
                abi.encodeCall(receiver.attempt, (WETH, 1 ether))
            );
            assertFalse(success, "same-asset collateral unexpectedly backed flash debt");
            // Aave V3 ValidationLogic uses error code "12" for
            // HEALTH_FACTOR_LOWER_THAN_LIQUIDATION_THRESHOLD.
            assertGe(reason.length, 4, "missing custom-error selector");
            bytes4 selector;
            assembly {
                selector := mload(add(reason, 32))
            }
            assertEq(selector, bytes4(0x6679996d), "expected HealthFactorLowerThanLiquidationThreshold");
            (uint256 collateral, uint256 debt,,,,) = POOL.getUserAccountData(address(receiver));
            assertEq(collateral, 0, "reverted attempt left collateral");
            assertEq(debt, 0, "reverted attempt left debt");
        }
    }
}
