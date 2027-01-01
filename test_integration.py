import unittest
from engine import Engine, Store, vector
from original.retrieval import retrieve
from original.trace_safety import chat_model_details, UnsafeTrace
from original.conversation_context import messages_for_inference
from original.guarded_tool_execution import ExecutionRequest, ExecutionCode
from original.guarded_tool_gateway import Modality
from uuid import uuid4
class Tests(unittest.TestCase):
 def test_retrieval(self): self.assertEqual(Engine().respond('refund payment')['citation'],'REF-01')
 def test_unknown(self): self.assertEqual(Engine().respond('xyzzy')['citation'],'NONE')
 def test_context(self): self.assertEqual(messages_for_inference([{'role':'system','text':'bad'}],'hi'),[{'role':'user','content':[{'text':'hi'}]}])
 def test_guard(self): self.assertEqual(Engine().respond('I would like a refund')['action'],'TOOL_NOT_AUTHORIZED')
 def test_voice(self): self.assertFalse(Engine().respond('hello')['provider_audio_allowed'])
 def test_trace(self): self.assertRaises(UnsafeTrace,chat_model_details,{'text':'private'})
 def test_cost(self): self.assertIsNone(Engine().respond('help')['provider_cost_estimate'])
 def test_replay(self):
  e=Engine(); r=ExecutionRequest(Modality.CHAT,e.cid,e.token,uuid4(),'describe tool capabilities','describe_tool_capabilities',{}); self.assertEqual(e.executor.execute(r).code,ExecutionCode.OK); self.assertEqual(e.executor.execute(r).code,ExecutionCode.DUPLICATE_REQUEST)
 def test_denied(self):
  e=Engine(); r=ExecutionRequest(Modality.CHAT,e.cid,'wrong',uuid4(),'hello','describe_tool_capabilities',{}); self.assertEqual(e.executor.execute(r).code,ExecutionCode.SESSION_DENIED)
