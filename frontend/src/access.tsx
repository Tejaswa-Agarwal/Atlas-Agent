import { useState, type FormEvent } from 'react';
import { ShieldCheck } from 'lucide-react';
import { client, errorText, type Session, type User } from './api';
import { Brand, Button, ErrorNotice, Field } from './components';

export function Access({setup, invite, signedIn}: {setup: boolean; invite: string; signedIn: (session: Session) => void}) {
  const [mode, setMode] = useState(setup ? 'claim' : invite ? 'accept' : 'login');
  const [token, setToken] = useState(false);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const {remember, ...fields} = Object.fromEntries(form);
    setBusy(true); setError('');
    try {
      const {csrf, id, role, version} = await client()<Pick<Session, 'csrf' | 'version'> & User>('browser/' + mode, 'POST', mode === 'login' ? {...fields,remember:remember !== undefined} : fields);
      signedIn({setup: false, user: {id, role}, csrf, version});
    } catch (failure) { setError(errorText(failure)); }
    finally { setBusy(false); }
  }
  return <div className="login-gate">
    <section className="login-gate__card">
      <header className="login-gate__header"><Brand/>
      <h1 className="login-gate__title">{mode === 'claim' ? 'Sovereign Workspace' : mode === 'accept' ? 'Accept invitation' : 'Sign in to Atlas'}</h1>
      <p className="login-gate__sub">{mode === 'claim' ? 'Initialize your self-hosted Atlas workspace.' : 'Access your Atlas workspace.'}</p></header>
      <div className="segments">{[['claim', 'Owner Setup'], ['accept', 'Accept Invite'], ['login', 'Operator Login']].map(([key, label]) =>
        <Button key={key} aria-pressed={mode === key} disabled={setup ? key !== 'claim' : key === 'claim'} onClick={() => {setMode(key); setError('');}}>{label}</Button>)}</div>
      <form onSubmit={submit} key={mode} className="login-gate__form">
        {mode === 'login' && <Field name="Access method"><select value={token ? 'token' : 'account'} onChange={e => setToken(e.target.value === 'token')}><option value="account">Account</option><option value="token">Bearer token</option></select></Field>}
        {mode === 'login' && token ? <Field name="Bearer token"><input type="password" name="token" required autoComplete="off"/></Field> : <>
          <Field name="Operator login"><input name="login" required autoComplete="username" maxLength={64}/></Field>
          <Field name="Passphrase"><input name="password" type="password" required minLength={mode === 'login' ? undefined : 12} autoComplete={mode === 'login' ? 'current-password' : 'new-password'}/></Field>
          {mode !== 'login' && <Field name={mode === 'claim' ? 'Owner setup code' : 'Invitation code'}><input type="password" name="code" defaultValue={mode === 'accept' ? invite : ''} required autoComplete="off"/></Field>}
        </>}
        {mode === 'login' && <label className="account-checkbox"><input name="remember" type="checkbox"/> Remember me on this device</label>}
        <ErrorNotice message={error}/>
        <Button className="primary" type="submit" disabled={busy}><ShieldCheck size={16}/>{busy ? 'Connecting…' : mode === 'claim' ? 'Initialize Sovereign Workspace' : 'Continue'}</Button>
      </form>
    </section>
  </div>;
}
