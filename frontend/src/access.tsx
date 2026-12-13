import { useEffect, useState, type FormEvent } from 'react';
import { ShieldCheck } from 'lucide-react';
import { client, errorText, type Session, type User } from './api';
import { Brand, Button, ErrorNotice, Field } from './components';

export function Access({setup, invite, recovery, recovered, verification, verified, enrollment, publicRegistration, signedIn}: {setup: boolean; invite: string; recovery:string; recovered:()=>void; verification:string; verified:()=>void; enrollment:string; publicRegistration:boolean; signedIn: (session: Session) => void}) {
  const [mode, setMode] = useState(setup ? 'claim' : recovery ? 'reset' : verification ? 'verify' : enrollment ? 'register' : invite ? 'accept' : 'login');
  const [token, setToken] = useState(false);
  const [error, setError] = useState('');
  const [notice,setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [factorRequired,setFactorRequired] = useState(false);
  useEffect(() => {if (recovery && !setup) setMode('reset');
    else if (verification && !setup) setMode('verify');
    else if (enrollment && !setup) setMode('register');},[recovery,verification,enrollment,setup]);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const {remember, repeat, ...fields} = Object.fromEntries(form);
    setBusy(true); setError('');
    try {
      if (mode === 'verify') {
        await client()('browser/verify-email','POST',{code:verification});
        setMode('login');setNotice('Email address verified.');verified();
        return;
      }
      if (mode === 'signup') {
        await client()('browser/register-request','POST',fields);
        setNotice('If registration is available, Atlas will send a confirmation link.');
        return;
      }
      if (mode === 'forgot') {
        await client()('browser/forgot-password','POST',fields);
        setNotice('If a verified account can receive email, Atlas will send a recovery link.');
        return;
      }
      if (mode === 'reset') {
        if (fields.password !== repeat) throw new Error('The new passwords must match.');
        await client()('browser/reset','POST',{...fields,code:recovery});
        recovered();
        setMode('login');setNotice('Password reset. Sign in with your new password.');
        return;
      }
      const {csrf, id, role, version} = await client()<Pick<Session, 'csrf' | 'version'> & User>('browser/' + mode, 'POST', mode === 'login' ? {...fields,remember:remember !== undefined} : mode==='register' ? {...fields,code:enrollment} : fields);
      signedIn({setup: false, user: {id, role}, csrf, version});
    } catch (failure) {
      const reason=errorText(failure);
      if (reason==='Two-factor code required') setFactorRequired(true);
      else setError(reason);
    }
    finally { setBusy(false); }
  }
  return <div className="login-gate" data-step={mode}>
    <section className="login-gate__card">
      <header className="login-gate__header"><Brand/>
      <h1 className="login-gate__title">{mode === 'claim' ? 'Set up Atlas' : mode === 'accept' ? 'Accept invitation' : mode === 'reset' ? 'Reset password' : mode === 'forgot' ? 'Recover your account' : mode==='verify' ? 'Verify your email' : mode==='signup' || mode==='register' ? 'Create your Atlas account' : 'Sign in to Atlas'}</h1>
      {mode === 'claim' && <p className="login-gate__sub">Create the first owner account using your setup code.</p>}
      {mode === 'accept' && <p className="login-gate__sub">Choose your username and password to join this workspace.</p>}
      </header>
      {notice && <p role="status">{notice}</p>}
      <form onSubmit={submit} key={mode} className="login-gate__form">
        {mode === 'login' && <Field name="Access method"><select value={token ? 'token' : 'account'} onChange={e => {setToken(e.target.value === 'token');setFactorRequired(false);}}><option value="account">Account</option><option value="token">Bearer token</option></select></Field>}
        {mode==='verify' ? <p>Confirm this email address for your Atlas account.</p> :
          mode==='signup' ? <Field name="Email address"><input type="email" name="email" required maxLength={254} autoComplete="email"/></Field> :
          mode==='forgot' ? <><Field name="Verified email address"><input type="email" name="email" required maxLength={254} autoComplete="email"/></Field>
            <p className="muted">If the installation has no email relay, contact its owner for a private recovery link.</p></> :
          mode==='reset' ? <>
          <Field name="New password"><input name="password" type="password" required minLength={12} maxLength={256} autoComplete="new-password"/></Field>
          <Field name="Confirm new password"><input name="repeat" type="password" required minLength={12} maxLength={256} autoComplete="new-password"/></Field>
        </> : mode === 'login' && token ? <Field name="Bearer token"><input type="password" name="token" required autoComplete="off"/></Field> : <>
          {mode==='register' && <Field name="Display name"><input name="name" required maxLength={100} autoComplete="name"/></Field>}
          <Field name="Username"><input aria-label="Username" name="login" required autoComplete="username" maxLength={64}/></Field>
          <Field name="Password"><input aria-label="Password" name="password" type="password" required minLength={mode === 'login' ? undefined : 12} autoComplete={mode === 'login' ? 'current-password' : 'new-password'}/></Field>
          {(mode==='claim' || mode==='accept') && <Field name={mode === 'claim' ? 'Owner setup code' : 'Invitation code'}><input type="password" name="code" defaultValue={mode === 'accept' ? invite : ''} required autoComplete="off"/></Field>}
        </>}
        {mode === 'login' && factorRequired && <Field name="Authenticator or recovery code"><input name="factor" required
          maxLength={32} autoFocus autoComplete="one-time-code"/></Field>}
        {mode === 'login' && <label className="account-checkbox"><input name="remember" type="checkbox"/> Remember me on this device</label>}
        <ErrorNotice message={error}/>
        <Button className="primary" type="submit" disabled={busy}><ShieldCheck size={16}/>{busy ? 'Connecting…' : mode === 'claim' ? 'Create workspace' : mode==='reset' ? 'Reset password' : mode==='verify' ? 'Verify email' : mode==='forgot' ? 'Send recovery link' : mode==='signup' ? 'Send registration link' : mode==='register' ? 'Create account' : 'Continue'}</Button>
        {mode==='login' && !token && <Button onClick={()=>{setError('');setMode('forgot');}}>Forgot password?</Button>}
        {mode==='login' && publicRegistration && <Button onClick={()=>{setError('');setMode('signup');}}>Create an account</Button>}
        {(mode==='forgot' || mode==='signup') && <Button onClick={()=>{setMode('login');setNotice('');}}>Back to sign in</Button>}
      </form>
      {!setup && (mode==='login' || mode==='accept') && <Button className="access-switch" onClick={() => {
        setMode(mode==='login'?'accept':'login'); setToken(false); setFactorRequired(false); setNotice(''); setError('');
      }}>{mode==='login'?'Accept an invitation':'Back to sign in'}</Button>}
    </section>
  </div>;
}
