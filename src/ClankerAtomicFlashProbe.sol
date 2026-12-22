// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface IWETHProbe { function deposit() external payable; }
interface IERC20Probe {
    function approve(address spender, uint256 amount) external returns (bool);
    function balanceOf(address account) external view returns (uint256);
}
interface IAavePoolProbe {
    function flashLoanSimple(address receiverAddress,address asset,uint256 amount,bytes calldata params,uint16 referralCode) external;
}
interface IUniswapRouterProbe {
    struct ExactInputSingleParams {
        address tokenIn; address tokenOut; uint24 fee; address recipient;
        uint256 deadline; uint256 amountIn; uint256 amountOutMinimum; uint160 sqrtPriceLimitX96;
    }
    function exactInputSingle(ExactInputSingleParams calldata params) external payable returns (uint256 amountOut);
}
interface IUniPoolProbe {
    function slot0() external view returns (uint160,int24,uint16,uint16,uint16,uint8,bool);
    function observe(uint32[] calldata secondsAgos) external view returns (int56[] memory,uint160[] memory);
    function token0() external view returns(address);
    function token1() external view returns(address);
}

contract ClankerAtomicFlashProbe {
    address public constant AAVE = 0xA238Dd80C259a72e81d7e4664a9801593F98d1c5;
    address public constant ROUTER = 0x2626664c2603336E57B271c5C0b26F421741e481;
    address public constant WETH = 0x4200000000000000000000000000000000000006;
    address public constant CLANKER = 0x1bc0c42215582d5A085795f4baDbaC3ff36d1Bcb;
    address public constant POOL = 0xC1a6FBeDAe68E1472DbB91FE29B51F7a0Bd44F97;
    address public immutable owner;
    uint256 public lastPremium;
    uint256 public lastBought;
    uint256 public lastSold;
    uint160 public sqrtBefore;
    uint160 public sqrtAfterBuy;
    uint160 public sqrtAfterSell;
    int56 public twap5Before;
    int56 public twap5AfterBuy;
    int56 public twap60Before;
    int56 public twap60AfterBuy;
    int56 public twap1800Before;
    int56 public twap1800AfterBuy;

    event AtomicProbe(uint256 amount,uint256 premium,uint256 bought,uint256 sold,
        uint160 beforeSqrt,uint160 afterBuySqrt,uint160 afterSellSqrt,
        int56 before5,int56 after5,int56 before60,int56 after60,int56 before1800,int56 after1800,
        uint256 finalWethBalance);

    constructor() { owner = msg.sender; }

    function fund() external payable { require(msg.sender == owner, "owner"); IWETHProbe(WETH).deposit{value: msg.value}(); }

    function run(uint256 amount) external {
        require(msg.sender == owner, "owner");
        IAavePoolProbe(AAVE).flashLoanSimple(address(this), WETH, amount, bytes(""), 0);
    }

    function executeOperation(address asset,uint256 amount,uint256 premium,address initiator,bytes calldata)
        external returns (bool)
    {
        require(msg.sender == AAVE && initiator == address(this) && asset == WETH, "invalid callback");
        IUniPoolProbe p = IUniPoolProbe(POOL);
        (sqrtBefore,,,,,,) = p.slot0();
        (int56[] memory c5,) = p.observe(_ago(5)); twap5Before = c5[1]-c5[0];
        (int56[] memory c60,) = p.observe(_ago(60)); twap60Before = c60[1]-c60[0];
        (int56[] memory c1800,) = p.observe(_ago(1800)); twap1800Before = c1800[1]-c1800[0];

        IERC20Probe(WETH).approve(ROUTER, amount);
        uint256 bought = IUniswapRouterProbe(ROUTER).exactInputSingle(
            IUniswapRouterProbe.ExactInputSingleParams(WETH,CLANKER,10000,address(this),block.timestamp,amount,0,0));
        lastBought = bought;
        (sqrtAfterBuy,,,,,,) = p.slot0();
        (c5,) = p.observe(_ago(5)); twap5AfterBuy = c5[1]-c5[0];
        (c60,) = p.observe(_ago(60)); twap60AfterBuy = c60[1]-c60[0];
        (c1800,) = p.observe(_ago(1800)); twap1800AfterBuy = c1800[1]-c1800[0];

        IERC20Probe(CLANKER).approve(ROUTER, bought);
        uint256 sold = IUniswapRouterProbe(ROUTER).exactInputSingle(
            IUniswapRouterProbe.ExactInputSingleParams(CLANKER,WETH,10000,address(this),block.timestamp,bought,0,0));
        lastSold = sold;
        (sqrtAfterSell,,,,,,) = p.slot0();
        lastPremium = premium;
        IERC20Probe(WETH).approve(AAVE, amount + premium);
        emit AtomicProbe(amount,premium,bought,sold,sqrtBefore,sqrtAfterBuy,sqrtAfterSell,
            twap5Before,twap5AfterBuy,twap60Before,twap60AfterBuy,twap1800Before,twap1800AfterBuy,
            IERC20Probe(WETH).balanceOf(address(this)));
        return true;
    }
    function _ago(uint32 secondsAgo) private pure returns (uint32[] memory a) {
        a = new uint32[](2); a[0]=secondsAgo; a[1]=0;
    }
}
