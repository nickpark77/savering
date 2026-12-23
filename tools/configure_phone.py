"""Run from the U server. Secrets are never echoed or passed as command arguments."""
import os,sys,json,re,getpass,secrets
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from cryptography.fernet import Fernet
from integrations import ROOT,CONFIG,SECRETS
def main():
 os.umask(0o077);SECRETS.mkdir(parents=True,exist_ok=True);os.chmod(SECRETS,0o700)
 for n,v in [("fernet.key",Fernet.generate_key()),("live-access.key",secrets.token_urlsafe(40).encode())]:
  p=SECRETS/n
  if not p.exists():p.write_bytes(v)
  os.chmod(p,0o600)
 c=json.loads(CONFIG.read_text()) if CONFIG.exists() else {"model_url":"http://127.0.0.1:11435","model":"qwen3:4b"}
 if c.get("phone_provider")!="TWILIO_TEST":
  raise SystemExit("현재 기준은 선정 후 제공 CSP·기관 승인 통신 연동입니다. 이 도구는 기존 Twilio 검증 어댑터용이며 지금은 계정 입력·가입을 진행하지 않습니다.")
 print("세이브링 전화 연동 설정. 입력값은 화면에 표시되지 않습니다. 빈 입력은 기존 값을 유지합니다.")
 for k,label in [("account_sid","Twilio Account SID"),("auth_token","Twilio Auth Token"),("from_number","인증된 발신번호 (+국가번호 포함)"),("public_base","공개 HTTPS 기본 주소")]:
  value=getpass.getpass(label+": ").strip()
  if value:c[k]=value.rstrip("/") if k=="public_base" else value
 if not c.get("owner_cipher"):
  number=getpass.getpass("본인 또는 수신에 동의한 시험번호 (+국가번호 포함): ").strip()
  if not re.fullmatch(r"\+[1-9][0-9]{7,14}",number):raise SystemExit("시험번호 형식이 올바르지 않습니다.")
  if input("이 번호 수신자의 시험 수신 동의가 있습니까? yes: ").strip()!="yes":raise SystemExit("동의 확인 전에는 저장하지 않습니다.")
  c["owner_cipher"]=Fernet((SECRETS/"fernet.key").read_bytes()).encrypt(number.encode()).decode()
  c["owner_mask"]="***-****-"+number[-4:]
  c["consent"]="owner setup confirmed"
 if not re.fullmatch(r"AC[0-9a-fA-F]{32}",c.get("account_sid","")):raise SystemExit("Account SID 형식 오류")
 if not re.fullmatch(r"\+[1-9][0-9]{7,14}",c.get("from_number","")):raise SystemExit("발신번호 형식 오류")
 if not c.get("auth_token") or not c.get("public_base","").startswith("https://"):raise SystemExit("Auth Token과 HTTPS 주소가 필요합니다.")
 CONFIG.parent.mkdir(exist_ok=True);tmp=CONFIG.with_suffix(".pending")
 tmp.write_text(json.dumps(c,ensure_ascii=False,indent=2));os.chmod(tmp,0o600);tmp.replace(CONFIG)
 print("서버 설정을 저장했습니다. 웹의 AI·전화 연동에서 관리 인증 → 연동 검사 → 본인 번호 실제 전화를 실행하세요.")
 print("관리키 파일: data/secrets/live-access.key (공유하거나 채팅에 보내지 마세요)")
if __name__=="__main__":main()
