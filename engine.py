import hashlib, math, re, time
from threading import Lock
from uuid import uuid4
from dataclasses import asdict
from original.retrieval import retrieve
from original.conversation_context import messages_for_inference
from original.guarded_tool_gateway import GuardedToolGateway, Modality, DecisionCode
from original.guarded_tool_execution import GuardedToolExecution, ExecutionRequest
from original.trace_safety import trace_step, trace_status, trace_elapsed_ms
from original.observability_pricing import estimate_model_cost
from original.voice_speech_coordinator import VoiceSpeechCoordinator, GatewayDisposition
from chunking import chunk_document

DOCS={'REF-01':'# Refunds\nRefund payment reimbursement requests within 14 calendar days require human review.', 'CAN-01':'# Cancellation\nCancel subscription membership requests require human review.', 'SUP-01':'# Support\nTechnical support help error problem requests require human review.'}
def vector(text):
    v=[0.0]*1024
    for word in re.findall(r'[a-z]+',text.lower()):
        v[int.from_bytes(hashlib.sha256(word.encode()).digest()[:4],'big')%1024]+=1
    norm=math.sqrt(sum(x*x for x in v)) or 1
    return [x/norm for x in v]
class Cursor:
    def __enter__(self): return self
    def __exit__(self,*args): pass
    def execute(self,sql,params):
        import json
        q,tier,entitlement,_,k=params
        assert tier=='standard' and entitlement=='general'
        q=json.loads(q); rows=[]
        for key,doc in DOCS.items():
            for c in chunk_document(doc):
                score=sum(a*b for a,b in zip(q,vector(c.text)))
                rows.append((f'{key}-{c.index}',key,key,'1',c.heading,c.text,score))
        self.rows=sorted(rows,key=lambda r:r[-1],reverse=True)[:k]
    def fetchall(self): return self.rows
class Store:
    def cursor(self): return Cursor()
class Engine:
    def __init__(self,limit=10):
        self.limit=limit; self.history=[]; self.count=0; self.lock=Lock(); self.cid=uuid4(); self.token=uuid4().hex
        self.gateway=GuardedToolGateway(self.verify); self.executor=GuardedToolExecution(self.gateway)
        self.voice=VoiceSpeechCoordinator(conversation_id=self.cid,verify_session=self.verify_bool,gateway=self.voice_gate)
    def verify(self,cid,token):
        if cid!=self.cid or token!=self.token: raise ValueError('Denied')
    def verify_bool(self,cid,token):
        self.verify(cid,token); return True
    def voice_gate(self,cid,token,text):
        d=self.gateway.evaluate(modality=Modality.VOICE,conversation_id=cid,session_token=token,finalized_text=text)
        return {DecisionCode.NOT_AUTHORIZED:GatewayDisposition.DENIED_ACCOUNT_ACTION,DecisionCode.NO_TOOL_INTENT:GatewayDisposition.NO_TOOL_INTENT}.get(d.code,GatewayDisposition.SESSION_DENIED)
    def respond(self,message):
        if not isinstance(message,str) or not message.strip() or len(message)>1000 or any(ord(c)<32 and c not in '\n\t' for c in message): raise ValueError('Invalid input')
        with self.lock:
            if self.count>=self.limit: raise RuntimeError('Limit')
            start=time.monotonic(); context=messages_for_inference(self.history,message)
            query=message
            if re.search(r'\b(that|again|previous)\b',message,re.I) and self.history: query=self.history[-2]['text']+' '+message
            r=retrieve(Store(),vector(query),tier='standard',entitlement='general',threshold=.18,top_k=3)
            hit=r.matches[0] if r.verified else None
            policy=hit.content if hit else 'No verified evidence; human review required.'
            decision=self.gateway.evaluate(modality=Modality.CHAT,conversation_id=self.cid,session_token=self.token,finalized_text=message)
            diagnostic=None
            if message.strip().lower()=='describe tool capabilities':
                diagnostic=self.executor.execute(ExecutionRequest(Modality.CHAT,self.cid,self.token,uuid4(),message,'describe_tool_capabilities',{})).code.value
            plan=self.voice.finalized_user(message_id=uuid4(),session_token=self.token,text=message)
            self.history.extend([{'role':'user','text':message},{'role':'assistant','text':policy}]); self.count+=1
            return {'policy':policy,'citation':hit.document_id if hit else 'NONE','retrieved_chunks':[asdict(x) for x in r.matches],'verified':r.verified,'abstention_reason':r.abstention_reason,'context_turns':len(context),'action':decision.code.value,'diagnostic':diagnostic,'executed':False,'approval_required':True,'voice_disposition':plan.disposition.value if plan else 'BLOCK','provider_audio_allowed':False,'provider':'offline_hash_vector','remaining':self.limit-self.count,'audit':{'step':trace_step('retrieval'),'status':trace_status('completed'),'elapsed_ms':trace_elapsed_ms(round((time.monotonic()-start)*1000))},'simulated_tokens':len(message.split())+len(policy.split()),'actual_cloud_cost_usd':0,'provider_cost_estimate':estimate_model_cost(None,None)}
