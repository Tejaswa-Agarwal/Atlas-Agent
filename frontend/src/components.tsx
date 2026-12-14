import { useEffect, useRef, type ReactNode, type ButtonHTMLAttributes } from 'react';
import { SurfaceTitle } from './shell';
import { Ellipsis, SquareTerminal, X } from 'lucide-react';

export function Brand() {
  return <span className="brand"><span><SquareTerminal size={15}/></span>Atlas</span>;
}
export function Button({className = '', ...props}: ButtonHTMLAttributes<HTMLButtonElement>) {
  return <button type="button" className={'button ' + className} {...props}/>;
}
export function IconButton({label, children, ...props}: ButtonHTMLAttributes<HTMLButtonElement> & {label: string}) {
  return <Button aria-label={label} title={label} {...props} className={'icon-button ' + (props.className ?? '')}>{children}</Button>;
}
export function Field({name, children}: {name: string; children: ReactNode}) {
  return <label className="field"><span>{name}</span>{children}</label>;
}
export function ErrorNotice({message}: {message: string}) {
  return message ? <p className="error" role="alert">{message}</p> : null;
}
export function Modal({title, children, close, preview=false, editor}: {editor?:string;preview?:boolean;title: string; children: ReactNode; close: () => void}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const previous = document.activeElement;
    const dialog = ref.current;
    const container = editor ? dialog?.parentElement : undefined;
    const scroll = container?.scrollTop ?? 0;
    if (container) {
      dialog?.show();
      container.scrollTop = 0;
    } else dialog?.showModal();
    return () => {
      dialog?.close();
      if (container) container.scrollTop = scroll;
      if (previous instanceof HTMLElement && previous.isConnected) previous.focus({preventScroll:true});
    };
  }, [editor]);
  return <dialog ref={ref} aria-label={title} onCancel={close} onKeyDown={event => { if (event.key === "Escape") {event.preventDefault(); close();} }} className={preview?"modal document-reader":editor?"modal hy-editor":"modal"}>
    {editor && <SurfaceTitle><IconButton label="Close" onClick={close}><X size={18}/></IconButton></SurfaceTitle>}
    {editor && <button type="button" className="hy-parent" aria-label="Close" onClick={close}>‹　{editor}</button>}
    <header><h2>{title}</h2>{editor ? null : preview?<Button onClick={close}>Close</Button>:<IconButton label="Close" onClick={close}><X size={16}/></IconButton>}</header>{children}
  </dialog>;
}

export function SectionPicker({label, page, active, items}: {
  label: string; page: string; active: string; items: {id:string;label:string}[];
}) {
  return <select className="section-picker" aria-label={label} value={active}
    onChange={event => {location.hash = page + '?section=' + encodeURIComponent(event.target.value);}}>
    {items.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
  </select>;
}

export function ActionMenu({label, children}: {label: string; children: ReactNode}) {
  const root = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    function outside(event: PointerEvent) {
      if (root.current?.open && !root.current.contains(event.target as Node)) root.current.open = false;
    }
    document.addEventListener('pointerdown', outside);
    return () => document.removeEventListener('pointerdown', outside);
  }, []);
  return <details className="action-menu" ref={root}
    onBlur={event => {
      if (!event.currentTarget.contains(event.relatedTarget)) event.currentTarget.open = false;
    }}
    onKeyDown={event => {
      if (event.key === 'Escape' && event.currentTarget.open) {
        event.currentTarget.open = false;
        event.currentTarget.querySelector('summary')?.focus();
      }
    }}>
    <summary title={label} aria-label={label}><Ellipsis size={19}/></summary>
    <div onClick={() => {
      if (root.current) {
        root.current.open = false;
        root.current.querySelector('summary')?.focus();
      }
    }}>{children}</div>
  </details>;
}

export function EmptyState({title,hint}: {title:string;hint:string}) {
  return <div className="empty-state" role="status">
    <strong>{title}</strong><span>{hint}</span>
  </div>;
}

export function Disclosure({title,children}: {title:string;children:ReactNode}) {
  return <details className="disclosure"><summary>{title}</summary><div>{children}</div></details>;
}
