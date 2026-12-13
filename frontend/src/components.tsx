import { useEffect, useRef, type ReactNode, type ButtonHTMLAttributes } from 'react';
import { SquareTerminal, X } from 'lucide-react';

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
export function Modal({title, children, close}: {title: string; children: ReactNode; close: () => void}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} aria-label={title} onCancel={close} onKeyDown={event => { if (event.key === "Escape") {event.preventDefault(); close();} }} className="modal">
    <header><h2>{title}</h2><IconButton label="Close" onClick={close}><X size={16}/></IconButton></header>{children}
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
