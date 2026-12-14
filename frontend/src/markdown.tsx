import {Copy} from 'lucide-react';
import { useState } from 'react';
import Markdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import highlight from 'highlight.js/lib/core';
import bash from 'highlight.js/lib/languages/bash';
import javascript from 'highlight.js/lib/languages/javascript';
import json from 'highlight.js/lib/languages/json';
import python from 'highlight.js/lib/languages/python';
import sql from 'highlight.js/lib/languages/sql';
import typescript from 'highlight.js/lib/languages/typescript';
import { Button } from './components';

for (const [name, language] of Object.entries({bash,javascript,json,python,sql,typescript})) {
  highlight.registerLanguage(name, language);
}

export function CopyText({text, compact=false, label = 'Copy'}: {text: string; compact?:boolean; label?: string}) {
  const [status, setStatus] = useState('');
  return <Button title={label} aria-label={status || label} onClick={async () => {
    try {await navigator.clipboard.writeText(text);setStatus('Copied');}
    catch {setStatus('Copy unavailable');}
  }}>{status || (compact ? <Copy size={18} aria-hidden="true"/> : label)}</Button>;
}

function CodeBlock({language, text}: {language: string; text: string}) {
  const html = highlight.getLanguage(language) ? highlight.highlight(text, {language, ignoreIllegals:true}).value : undefined;
  return <pre className="code-block">
    <span className="code-bar"><span>{language || 'Code'}</span><CopyText text={text}/></span>
    {html === undefined ? <code>{text}</code> : <code dangerouslySetInnerHTML={{__html: html}}/>}
  </pre>;
}

export function MessageMarkdown({children}: {children: string}) {
  return <div className="markdown"><Markdown skipHtml remarkPlugins={[remarkGfm]} components={{
    table: ({children}) => <div className="markdown-table"><table>{children}</table></div>,
    img: ({alt}) => <span>{alt}</span>,
    pre: ({node, children}) => {
      const code = node?.children[0];
      if (code?.type !== 'element' || code.tagName !== 'code') return <pre>{children}</pre>;
      const classes = code.properties.className;
      const language = Array.isArray(classes) && classes.find(name => String(name).startsWith('language-'));
      const text = code.children.map(child => child.type === 'text' ? child.value : '').join('').replace(/\n$/, '');
      return <CodeBlock language={language ? String(language).slice(9) : ''} text={text}/>;
    },
  }}>{children}</Markdown></div>;
}
