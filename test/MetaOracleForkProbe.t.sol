// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

interface Vm {
    function createSelectFork(string calldata urlOrAlias) external returns (uint256);
    function envString(string calldata key) external returns (string memory);
    function envUint(string calldata key) external returns (uint256);
    function envAddress(string calldata key) external returns (address);
    function load(address target, bytes32 slot) external view returns (bytes32);
    function store(address target, bytes32 slot, bytes32 value) external;
    function etch(address target, bytes calldata code) external;
    function warp(uint256 newTimestamp) external;
    function expectRevert() external;
}

interface IMetaOracle {
    function primaryOracle() external view returns (address);
    function backupOracle() external view returns (address);
    function currentOracle() external view returns (address);
    function deviationThreshold() external view returns (uint256);
    function challengeTimelockDuration() external view returns (uint256);
    function healingTimelockDuration() external view returns (uint256);
    function challengeExpiresAt() external view returns (uint256);
    function healingExpiresAt() external view returns (uint256);
    function getDeviation() external view returns (uint256);
    function isDeviant() external view returns (bool);
    function canAcceptChallenge() external view returns (bool);
    function canAcceptHealing() external view returns (bool);
    function price() external view returns (uint256);
    function challenge() external;
    function revokeChallenge() external;
    function acceptChallenge() external;
    function heal() external;
    function revokeHealing() external;
    function acceptHealing() external;
}

interface IPriceSetter {
    function setPrice(uint256 value) external;
}

contract MockPriceOracle {
    uint256 public price;
    function setPrice(uint256 value) external { price = value; }
}


contract RevertingPriceOracle {
    function price() external pure returns (uint256) { revert("mock price failure"); }
}

contract MetaOracleForkProbe {
    Vm internal constant vm = Vm(address(uint160(uint256(keccak256("hevm cheat code")))));
    address internal constant MOCK_PRIMARY = address(0xA11CE);
    address internal constant MOCK_BACKUP = address(0xB0B);
    address internal constant MOCK_REVERTING = address(0xCAFE);

    IMetaOracle internal meta;
    MockPriceOracle internal mockCode;
    uint256 internal challengeDelay;
    uint256 internal healingDelay;

    function setUp() public {
        vm.createSelectFork(vm.envString("RPC_URL"));
        require(block.chainid == vm.envUint("EXPECTED_CHAIN_ID"), "wrong fork chain");
        meta = IMetaOracle(vm.envAddress("META_ORACLE"));
        address expectedPrimary = vm.envAddress("EXPECTED_PRIMARY");
        address expectedBackup = vm.envAddress("EXPECTED_BACKUP");
        uint256 expectedThreshold = vm.envUint("EXPECTED_THRESHOLD");
        challengeDelay = vm.envUint("EXPECTED_CHALLENGE_DELAY");
        healingDelay = vm.envUint("EXPECTED_HEALING_DELAY");

        // Validate the live proxy's storage layout before touching fork state.
        require(meta.primaryOracle() == expectedPrimary, "primary getter mismatch");
        require(meta.backupOracle() == expectedBackup, "backup getter mismatch");
        require(meta.currentOracle() == expectedPrimary, "unexpected current oracle");
        require(meta.deviationThreshold() == expectedThreshold, "threshold mismatch");
        require(meta.challengeTimelockDuration() == challengeDelay, "challenge delay mismatch");
        require(meta.healingTimelockDuration() == healingDelay, "healing delay mismatch");
        require(address(uint160(uint256(vm.load(address(meta), bytes32(uint256(0)))))) == expectedPrimary, "slot0 layout mismatch");
        require(address(uint160(uint256(vm.load(address(meta), bytes32(uint256(1)))))) == expectedBackup, "slot1 layout mismatch");
        require(uint256(vm.load(address(meta), bytes32(uint256(2)))) == expectedThreshold, "slot2 layout mismatch");
        require(uint256(vm.load(address(meta), bytes32(uint256(3)))) == challengeDelay, "slot3 layout mismatch");
        require(uint256(vm.load(address(meta), bytes32(uint256(4)))) == healingDelay, "slot4 layout mismatch");
        require(address(uint160(uint256(vm.load(address(meta), bytes32(uint256(5)))))) == expectedPrimary, "slot5 layout mismatch");

        mockCode = new MockPriceOracle();
        vm.etch(MOCK_PRIMARY, address(mockCode).code);
        vm.etch(MOCK_BACKUP, address(mockCode).code);
        vm.store(MOCK_PRIMARY, bytes32(uint256(0)), bytes32(uint256(10_000e18)));
        vm.store(MOCK_BACKUP, bytes32(uint256(0)), bytes32(uint256(10_000e18)));

        // Override only the fork's clone storage. No transaction is sent to a live chain.
        vm.store(address(meta), bytes32(uint256(0)), bytes32(uint256(uint160(MOCK_PRIMARY))));
        vm.store(address(meta), bytes32(uint256(1)), bytes32(uint256(uint160(MOCK_BACKUP))));
        vm.store(address(meta), bytes32(uint256(2)), bytes32(uint256(expectedThreshold)));
        vm.store(address(meta), bytes32(uint256(3)), bytes32(challengeDelay));
        vm.store(address(meta), bytes32(uint256(4)), bytes32(healingDelay));
        vm.store(address(meta), bytes32(uint256(5)), bytes32(uint256(uint160(MOCK_PRIMARY))));
        vm.store(address(meta), bytes32(uint256(6)), bytes32(0));
        vm.store(address(meta), bytes32(uint256(7)), bytes32(0));
    }

    function _setPrices(uint256 primary, uint256 backup) internal {
        IPriceSetter(MOCK_PRIMARY).setPrice(primary);
        IPriceSetter(MOCK_BACKUP).setPrice(backup);
    }

    function testBelowThresholdDoesNotStartChallenge() public {
        _setPrices(10_050e18, 10_000e18); // 0.50%
        require(!meta.isDeviant(), "0.50% incorrectly deviant");
        vm.expectRevert();
        meta.challenge();
    }

    function testExactlyOnePercentDoesNotStartChallenge() public {
        _setPrices(10_100e18, 10_000e18); // exactly 1.00%; contract uses >
        require(!meta.isDeviant(), "1.00% incorrectly deviant");
        vm.expectRevert();
        meta.challenge();
    }

    function testAboveThresholdChallengeSwitchAndHealing() public {
        _setPrices(10_101e18, 10_000e18); // 1.01%
        require(meta.isDeviant(), "1.01% not deviant");
        meta.challenge();
        uint256 expiry = meta.challengeExpiresAt();
        require(expiry == block.timestamp + challengeDelay, "wrong challenge expiry");
        require(!meta.canAcceptChallenge(), "challenge accepted too early");
        vm.warp(expiry);
        require(meta.canAcceptChallenge(), "challenge not acceptable at expiry");
        meta.acceptChallenge();
        require(meta.currentOracle() == MOCK_BACKUP, "did not switch to backup");
        require(meta.price() == 10_000e18, "price did not come from backup");

        _setPrices(10_000e18, 10_000e18);
        meta.heal();
        uint256 healExpiry = meta.healingExpiresAt();
        require(healExpiry == block.timestamp + healingDelay, "wrong healing expiry");
        vm.warp(healExpiry);
        require(meta.canAcceptHealing(), "healing not acceptable at expiry");
        meta.acceptHealing();
        require(meta.currentOracle() == MOCK_PRIMARY, "did not heal to primary");
    }

    function testChallengeCanBeRevokedAfterConvergence() public {
        _setPrices(10_101e18, 10_000e18);
        meta.challenge();
        _setPrices(10_050e18, 10_000e18);
        meta.revokeChallenge();
        require(meta.challengeExpiresAt() == 0, "challenge not revoked");
        require(meta.currentOracle() == MOCK_PRIMARY, "oracle switched unexpectedly");
    }

    function testSameDirectionPriceMoveDoesNotTripDeviation() public {
        _setPrices(11_000e18, 11_000e18);
        require(meta.getDeviation() == 0, "same move caused deviation");
        require(!meta.isDeviant(), "same move is deviant");
        vm.expectRevert();
        meta.challenge();
    }

    function testHealingCanBeRevokedAfterDeviationReturns() public {
        _setPrices(10_101e18, 10_000e18);
        meta.challenge();
        vm.warp(meta.challengeExpiresAt());
        meta.acceptChallenge();
        _setPrices(10_000e18, 10_000e18);
        meta.heal();
        require(meta.healingExpiresAt() > block.timestamp, "healing not started");
        _setPrices(10_101e18, 10_000e18);
        meta.revokeHealing();
        require(meta.healingExpiresAt() == 0, "healing not revoked");
        require(meta.currentOracle() == MOCK_BACKUP, "unexpected switch during revoke");
    }

    function testPrimaryPriceFailureFallsBackToBackup() public {
        _setPrices(10_000e18, 9_900e18);
        RevertingPriceOracle reverting = new RevertingPriceOracle();
        vm.etch(MOCK_PRIMARY, address(reverting).code);
        vm.store(address(meta), bytes32(uint256(5)), bytes32(uint256(uint160(MOCK_PRIMARY))));
        require(meta.price() == 9_900e18, "primary failure did not fall back to backup");
    }

    function testBackupPriceFailureFallsBackToPrimary() public {
        _setPrices(10_000e18, 10_000e18);
        vm.store(address(meta), bytes32(uint256(5)), bytes32(uint256(uint160(MOCK_BACKUP))));
        RevertingPriceOracle reverting = new RevertingPriceOracle();
        vm.etch(MOCK_BACKUP, address(reverting).code);
        require(meta.price() == 10_000e18, "backup failure did not fall back to primary");
    }

    function testDeviationIsCurrentNotCumulative() public {
        _setPrices(10_050e18, 10_000e18);
        require(!meta.isDeviant(), "first 0.50% stage deviant");
        _setPrices(10_100e18, 10_000e18);
        require(!meta.isDeviant(), "exact 1.00% stage deviant");
        _setPrices(10_101e18, 10_000e18);
        require(meta.isDeviant(), "1.01% cumulative path not deviant");
        meta.challenge();
        require(meta.challengeExpiresAt() > block.timestamp, "challenge not started");
    }
}
