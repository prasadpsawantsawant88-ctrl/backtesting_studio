'use client';
import {useEffect,useState} from 'react';
import {Banner,Button,Section,Select} from './ui';

type State={enabled:boolean;pending:string|null;files:string[]};
export function Backups(){
  const [info,setInfo]=useState<State>();
  const [name,choose]=useState('');
  const [busy,setBusy]=useState(false);
  const [note,setNote]=useState('');
  async function run(action?:string){
    if(action==='restore'&&!confirm('Restore '+name+' on the next launch? The database will be replaced. A recovery copy will be kept.'))return;
    setBusy(true);setNote('');
    try{
      const r=await fetch('/api/backups',{method:action?'POST':'GET',cache:'no-store',headers:{'Content-Type':'application/json','X-Studio':'backups'},body:action?JSON.stringify({action,name}):undefined});
      const v=await r.json();
      if(!r.ok)throw Error(v.detail);
      setInfo(v);choose(v.files[0]||'');
      if(action==='create')setNote('Backup saved. '+v.files[0]);
      if(action==='cancel')setNote('Restore cancelled.');
    }catch(e){setNote(e instanceof Error?e.message:'Unable to open backups.')}
    finally{setBusy(false)}
  }
  useEffect(()=>{void run()},[]);
  return <section className="grid gap-3 min-w-0">
    <Section title="Database backups"/>
    <p>Daily copies are kept for 14 launches on different days. Manual and recovery copies stay until removed. Backups contain database records only. Keep separate copies of CSV files and charts.</p>
    {note&&<p role="status" className="break-all">{note}</p>}
    {info&&<>
      {!info.enabled&&<Banner kind="warn">Use start.bat to enable restoration.</Banner>}
      <div><Button disabled={busy} onClick={()=>run('create')}>Create backup</Button></div>
      {info.pending?<Banner kind="warn">Restore scheduled for {info.pending}. Stop Studio and run start.bat again. To undo, restore the recovery copy made at startup. <Button disabled={busy} onClick={()=>run('cancel')}>Cancel restore</Button></Banner>:
        info.files.length>0&&<><label className="min-w-0">Available copies<Select value={name} onChange={e=>choose(e.target.value)}>{info.files.map(f=><option key={f}>{f}</option>)}</Select></label>
        <div><Button disabled={busy||!info.enabled||!name} onClick={()=>run('restore')}>Restore on restart</Button></div></>}
    </>}
  </section>
}
