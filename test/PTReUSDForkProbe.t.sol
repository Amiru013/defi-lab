// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface VmPTReUSD {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
}

interface IERC20PTReUSD {
    function balanceOf(address) external view returns (uint256);
    function decimals() external view returns (uint8);
}

interface IMorphoPTReUSD {
    function idToMarketParams(bytes32 id)
        external view returns (address loanToken, address collateralToken, address oracle, address irm, uint256 lltv);
    function market(bytes32 id)
        external view returns (uint128 totalSupplyAssets, uint128 totalSupplyShares, uint128 totalBorrowAssets, uint128 totalBorrowShares, uint128 lastUpdate, uint128 fee);
    function flashLoan(address token, uint256 assets, bytes calldata data) external;
}

interface IOraclePTReUSD {
    function price() external view returns (uint256);
}

contract PTReUSDForkProbe {
    VmPTReUSD constant vm = VmPTReUSD(address(uint160(uint256(keccak256("hevm cheat code")))));
    address constant MORPHO = 0xBBBBBbbBBb9cC5e90e3b3Af64bdAF62C37EEFFCb;
    address constant USDT = 0xdAC17F958D2ee523a2206206994597C13D831ec7;
    address constant PT_REUSD = 0x5fa2b8E778eefC416811cD13322faC6eB36f29E0;
    address constant ORACLE = 0x500c08C14004dc62934be8923db02B47bA07E27f;
    bytes32 constant MARKET_ID = 0xcafdf03ed1f5eeb2cce2107dd0ba55faa56b86757b8b4737dccc3b0734acf7ec;
    uint256 constant LLTV = 0.915e18;

    uint256 internal callbackCount;

    event ForkMarketSnapshot(
        uint256 indexed blockNumber,
        address loanToken,
        address collateralToken,
        address oracle,
        uint256 lltv,
        uint256 oraclePrice,
        uint256 supplyAssets,
        uint256 borrowAssets,
        uint256 lastUpdate
    );
    event FlashLoanRepaid(uint256 amount, uint256 lenderBalanceBefore, uint256 lenderBalanceAfter);

    function setUp() public {
        vm.createSelectFork(vm.envString("RPC_URL"));
        require(block.chainid == 1, "wrong chain");
    }

    function testForkReadsExactPTReUSDMarketAndOracle() public {
        (address loan, address collateral, address oracle,, uint256 lltv) =
            IMorphoPTReUSD(MORPHO).idToMarketParams(MARKET_ID);
        require(loan == USDT, "loan token mismatch");
        require(collateral == PT_REUSD, "collateral token mismatch");
        require(oracle == ORACLE, "oracle mismatch");
        require(lltv == LLTV, "LLTV mismatch");
        require(IERC20PTReUSD(USDT).decimals() == 6, "USDT decimals mismatch");
        uint256 oraclePrice = IOraclePTReUSD(ORACLE).price();
        require(oraclePrice > 0, "oracle returned zero");
        (uint128 supplyAssets,,uint128 borrowAssets,,uint128 lastUpdate,) =
            IMorphoPTReUSD(MORPHO).market(MARKET_ID);
        emit ForkMarketSnapshot(
            block.number, loan, collateral, oracle, lltv, oraclePrice,
            supplyAssets, borrowAssets, lastUpdate
        );
    }

    function testMorphoUSDTFlashLoanCanBeRepaidAtomically() public {
        uint256 amount = 1_000e6;
        uint256 lenderBefore = IERC20PTReUSD(USDT).balanceOf(MORPHO);
        require(lenderBefore >= amount, "Morpho USDT inventory too small");
        uint256 borrowerBefore = IERC20PTReUSD(USDT).balanceOf(address(this));
        IMorphoPTReUSD(MORPHO).flashLoan(USDT, amount, bytes(""));
        uint256 lenderAfter = IERC20PTReUSD(USDT).balanceOf(MORPHO);
        uint256 borrowerAfter = IERC20PTReUSD(USDT).balanceOf(address(this));
        require(callbackCount == 1, "flashloan callback not observed");
        require(lenderAfter == lenderBefore, "flashloan lender balance not restored");
        require(borrowerAfter == borrowerBefore, "borrower retained flashloan funds");
        emit FlashLoanRepaid(amount, lenderBefore, lenderAfter);
    }

    function onMorphoFlashLoan(uint256 assets, bytes calldata) external {
        require(msg.sender == MORPHO, "unauthorized callback");
        callbackCount++;
        // USDT's approve implementation may return no data; accept either empty
        // return data or an ABI-encoded true, while still rejecting call failures.
        (bool ok, bytes memory result) = USDT.call(
            abi.encodeWithSelector(bytes4(keccak256("approve(address,uint256)")), MORPHO, assets)
        );
        require(ok, "USDT approval call failed");
        require(result.length == 0 || (result.length >= 32 && abi.decode(result, (bool))), "USDT approval rejected");
    }
}
