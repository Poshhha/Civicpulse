import os
import unittest
from email.message import EmailMessage
from unittest.mock import patch
from backend import mail_utils

class TestMail(unittest.TestCase):
    def test_map_edges(self):
        self.assertIn("query=5.4%2C100.3",mail_utils.maps_link(5.4,100.3))
        for lat,lon in [(None,0),(91,1),(float('nan'),1),(4,181)]:
            self.assertIsNone(mail_utils.maps_link(lat,lon))

    def test_bilingual_report_keeps_original_description_and_map(self):
        row=dict(council="MBPP", complaint_id="T-1",category="blocked_drain",
                 description="Longkang tersumbat",latitude=5.4,longitude=100.3,address="Test location")
        facts=dict(priority="high",hypotheses=["Debris"],related=2,inspect=["Inspect","Verify","Extra"])
        owner=dict(full_name="Test Resident",email="resident@example.test")
        body=mail_utils.referral_body(row,facts,owner,photo=True)
        for value in ("Longkang tersumbat","https://www.google.com/maps/search/",
                      "resident@example.test","submitted photograph","Possible cause: Debris"):
            self.assertIn(value,body)
        self.assertNotIn("Extra",body)
        row["latitude"]=None
        self.assertNotIn("Map:",mail_utils.referral_body(row,facts,owner,photo=False))
        self.assertNotIn("submitted photograph",mail_utils.referral_body(row,facts,owner,photo=False))

    def test_missing_password_and_wrong_sender(self):
        with patch.dict(os.environ,{},clear=True):
            with self.assertRaises(ValueError): mail_utils.smtp_config()
        with patch.dict(os.environ,{"CP_SMTP_USER":"test@gmail.com","CP_SMTP_PASSWORD":"fake",
                                    "CP_SMTP_FROM":"other@gmail.com"},clear=True):
            with self.assertRaises(ValueError): mail_utils.smtp_config()

    def test_starttls_and_auth_only(self):
        with patch.dict(os.environ,{"CP_SMTP_USER":"test@gmail.com",
                                    "CP_SMTP_PASSWORD":"abcd efgh ijkl mnop"},clear=True),                 patch.object(mail_utils.smtplib,"SMTP") as smtp:
            mail_utils.authenticate_only()
            client=smtp.return_value
            client.starttls.assert_called_once()
            client.login.assert_called_once_with("test@gmail.com","abcdefghijklmnop")
            client.sendmail.assert_not_called()
            client.close.assert_called_once()

    def test_sender_frozen(self):
        msg=EmailMessage()
        msg["From"]="test@gmail.com"
        msg.set_content("Test")
        mail_utils.check_frozen_sender(msg.as_bytes(),"test@gmail.com")
        with self.assertRaises(ValueError): mail_utils.check_frozen_sender(msg.as_bytes(),"other@gmail.com")

if __name__ == '__main__':
    unittest.main()
