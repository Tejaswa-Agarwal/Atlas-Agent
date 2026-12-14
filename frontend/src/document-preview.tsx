import {useEffect,useState} from 'react';
import {type Api,errorText} from './api';
import {Button,ErrorNotice,Modal} from './components';

type Content = {text:string;partial:boolean};

export function DocumentPreview({api,path,name,size}:{api:Api;path:string;name:string;size:number}) {
  const [open,setOpen]=useState(false);
  const [content,setContent]=useState<Content>();
  const [error,setError]=useState('');
  const image = /[.](png|jpe?g)$/i.test(name);
  useEffect(()=>{
    if (!open || image) return;
    const controller=new AbortController();
    api<Content>(path+'/preview','GET',undefined,controller.signal).then(value=>{
      if (!controller.signal.aborted) setContent(value);
    }).catch(reason=>{if (!controller.signal.aborted) setError(errorText(reason));});
    return ()=>controller.abort();
  },[open,path,api,image]);
  if (size>8388608 || !/[.](docx|pptx|xlsx|pdf|png|jpe?g)$/i.test(name)) return null;
  return <>
    <Button aria-label={'Preview '+name} onClick={()=>{setContent(undefined);setError('');setOpen(true);}}>Preview</Button>
    {open && <Modal preview title={name} close={()=>setOpen(false)}>
      {error?<ErrorNotice message={error}/>:image?
        <img className="block max-w-full" alt={'Preview of '+name} src={'/v1/'+path+'/preview'} onError={()=>setError('Image preview unavailable. Check access and image size.')}/>:
        content?<><p className="muted">
        {content.partial?'Partial text preview':'Text preview'} · Images and layout omitted
      </p><pre className="artifact-preview">{content.text || 'No readable text found.'}</pre></>:<p role="status">Loading…</p>}
    </Modal>}
  </>;
}
