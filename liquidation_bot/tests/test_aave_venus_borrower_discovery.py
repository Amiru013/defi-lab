import unittest
from web3 import Web3
from liquidation_bot.aave_venus_borrower_discovery import (
    topic_address, aave_is_liquidatable, venus_is_liquidatable
)

class AaveVenusBorrowerDiscoveryTests(unittest.TestCase):
    def test_extract_topic_address(self):
        address="0x1234567890abcdef1234567890abcdef12345678"
        topic=bytes.fromhex("00"*12+address[2:])
        self.assertEqual(topic_address(topic).lower(),address.lower())

    def test_aave_liquidatable(self):
        self.assertTrue(aave_is_liquidatable(100,10**18-1))
        self.assertFalse(aave_is_liquidatable(0,0))
        self.assertFalse(aave_is_liquidatable(100,10**18))

    def test_venus_liquidatable(self):
        self.assertTrue(venus_is_liquidatable(0,1))
        self.assertFalse(venus_is_liquidatable(1,100))
        self.assertFalse(venus_is_liquidatable(0,0))

if __name__=="__main__": unittest.main()
