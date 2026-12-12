import importlib.util,pathlib,unittest,json
from unittest.mock import patch
p=pathlib.Path(__file__).resolve().parents[1]/'monitor.py';spec=importlib.util.spec_from_file_location('monitor',p);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
class MonitorTests(unittest.TestCase):
 def test_failure_threshold_and_dedup(self):
  s,e=m.advance({},False,100);self.assertIsNone(e);s,e=m.advance(s,False,160);self.assertEqual(e,'DOWN');s.update(notifiedDown=True,lastAlertAt=160);s,e=m.advance(s,False,220);self.assertIsNone(e);s,e=m.advance(s,False,3760);self.assertEqual(e,'DOWN')
 def test_recovery_requires_two_successes(self):
  s={'incidentActive':True,'notifiedDown':True,'failCount':2};s,e=m.advance(s,True,100);self.assertIsNone(e);s,e=m.advance(s,True,160);self.assertEqual(e,'RECOVERED')
 def test_no_recovery_alert_for_undelivered_incident(self):
  s={'incidentActive':True,'notifiedDown':False,'goodCount':1};s,e=m.advance(s,True,100);self.assertIsNone(e);self.assertFalse(s['incidentActive'])
 def test_login_checks_invalid_number_without_sms(self):
  login=next(x for x in m.PROBES if x[0]=='login');self.assertEqual(login[3]['mobile'],'invalid-number')
  with patch.object(m,'request',return_value=(400,json.dumps({'error':'INVALID_MOBILE'}),{})) as req:
   self.assertTrue(m.probe(login)['ok']);self.assertEqual(req.call_args.args[1]['mobile'],'invalid-number')
  with patch.object(m,'request',return_value=(403,json.dumps({'error':'INVALID_ORIGIN'}),{})):self.assertFalse(m.probe(login)['ok'])
 def test_catalogue_and_private_account_reject_misleading_200(self):
  with patch.object(m,'request',return_value=(200,json.dumps({'loans':[]}),{})):self.assertFalse(m.probe(next(x for x in m.PROBES if x[0]=='catalogue'))['ok'])
  with patch.object(m,'request',return_value=(200,json.dumps({'user':{}}),{})):self.assertFalse(m.probe(next(x for x in m.PROBES if x[0]=='private-account'))['ok'])
 def test_telegram_failure_never_exposes_token(self):
  with patch.object(m,'request',side_effect=RuntimeError('sensitive-url-token')):self.assertFalse(m.telegram({'botToken':'fixture-only','chatId':'123'},'test'))
  with patch.object(m,'request') as req:self.assertFalse(m.telegram({'botToken':'fixture-only'},'test'));req.assert_not_called()
if __name__=='__main__':unittest.main()
