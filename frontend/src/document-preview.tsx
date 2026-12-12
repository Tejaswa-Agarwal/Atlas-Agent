import {useEffect,useState} from 'react';
import {type Api,errorText} from './api';
import {Button,ErrorNotice,Modal} from './components';

type Content = {text:string;partial:boolean};

export function DocumentPreview({api,path,name,size}:{api:Api;path:string;name:string;size:number}) {
  const [open,setOpen]=useState(false);
  const [content,setContent]=useState<Content>();
  const [error,setError]=useState('');
  useEffect(()=>{
    if (!open) return;
    const controller=new AbortController();
    api<Content>(path+'/preview','GET',undefined,controller.signal).then(value=>{
      if (!controller.signal.aborted) setContent(value);
    }).catch(reason=>{if (!controller.signal.aborted) setError(errorText(reason));});
    return ()=>controller.abort();
  },[open,path,api]);
  if (size>8388608 || !/[.](docx|pptx|xlsx|pdf)$/i.test(name)) return null;
  return <>
    <Button aria-label={'Preview '+name} onClick={()=>{setContent(undefined);setError('');setOpen(true);}}>Preview</Button>
    {open && <Modal title={name} close={()=>setOpen(false)}>
      {error?<ErrorNotice message={error}/>:content?<><p className="muted">
        {content.partial?'Partial text preview':'Text preview'} · Images and layout omitted
      </p><pre className="artifact-preview">{content.text || 'No readable text found.'}</pre></>:<p role="status">Loading…</p>}
    </Modal>}
  </>;
}
