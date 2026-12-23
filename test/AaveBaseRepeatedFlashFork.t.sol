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

contract RepeatedFlashReceiver is IFlashLoanSimpleReceiver {
    address public immutable pool;
    constructor(address pool_) { pool = pool_; }

    function executeOperation(address asset, uint256 amount, uint256 premium, address initiator, bytes calldata) external returns (bool) {
        require(msg.sender == pool, "only pool");
        // Aave sets initiator to the caller of flashLoanSimple (the test contract).
        initiator;
        require(IERC20Minimal(asset).approve(pool, amount + premium), "approve failed");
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

    function testRepeatedSupplyDoesNotDoubleCountCollateral() public {
        uint256 unit = 1 ether;
        deal(WETH, address(this), 10 * unit);
        require(IERC20Minimal(WETH).approve(address(POOL), type(uint256).max), "approve failed");

        for (uint256 i; i < 10; ++i) {
            POOL.supply(WETH, unit, address(this), 0);
        }

        assertEq(IERC20Minimal(AWETH).balanceOf(address(this)), 10 * unit, "aWETH balance mismatch");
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

    function testRepeatedFlashLoanSimpleSettlesEachTime() public {
        RepeatedFlashReceiver receiver = new RepeatedFlashReceiver(address(POOL));
        deal(WETH, address(receiver), 0.01 ether);

        uint256 amount = 0.1 ether;
        for (uint256 i; i < 5; ++i) {
            POOL.flashLoanSimple(address(receiver), WETH, amount, "", 0);
        }

        assertLe(IERC20Minimal(WETH).balanceOf(address(receiver)), 0.01 ether, "unexpected receiver balance");
    }
}
