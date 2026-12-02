import { useState, type ReactNode } from 'react';
import Markdown from 'react-markdown';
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

function CodeBlock({language, children}: {language: string; children: ReactNode}) {
  const [status, setStatus] = useState('');
  const text = String(children ?? '').replace(/\n$/, '');
  const html = highlight.getLanguage(language) ? highlight.highlight(text, {language, ignoreIllegals:true}).value : undefined;
  return <span className="code-block">
    <span className="code-bar"><span>{language || 'Code'}</span><Button onClick={async () => {
      try {await navigator.clipboard.writeText(text);setStatus('Copied');}
      catch {setStatus('Copy unavailable');}
    }}>{status || 'Copy'}</Button></span>
    {html === undefined ? <code>{text}</code> : <code dangerouslySetInnerHTML={{__html: html}}/>}
  </span>;
}

export function MessageMarkdown({children}: {children: string}) {
  return <div className="markdown"><Markdown components={{
    img: ({alt}) => <span>{alt}</span>,
    code: ({className, children}) => className?.startsWith('language-')
      ? <CodeBlock language={className.slice(9)}>{children}</CodeBlock>
      : <code>{children}</code>,
  }}>{children}</Markdown></div>;
}
