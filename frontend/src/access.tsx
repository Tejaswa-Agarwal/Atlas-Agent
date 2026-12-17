import { useEffect, useState, type FormEvent } from 'react';
import { Eye, EyeOff, Terminal } from 'lucide-react';
import { client, errorText, type Session, type User } from './api';
import { Button, ErrorNotice, Field } from './components';

function Password({label,name,current=false}:{label:string;name:string;current?:boolean}) {
  const [shown,setShown]=useState(false);
  return <div className="hy-password">
    <Field name={label}><input name={name} aria-label={label} type={shown?'text':'password'} required
      minLength={current?undefined:12} maxLength={current?undefined:256} autoComplete={current?'current-password':'new-password'}/></Field>
    <button type="button" aria-label={shown?'Hide password':'Show password'} aria-pressed={shown}
      onMouseDown={e=>e.preventDefault()} onClick={()=>setShown(!shown)}>{shown?<EyeOff/>:<Eye/>}</button>
  </div>;
}

export function Access({setup, invite, recovery, recovered, verification, verified, enrollment, publicRegistration, signedIn}: {setup: boolean; invite: string; recovery:string; recovered:()=>void; verification:string; verified:()=>void; enrollment:string; publicRegistration:boolean; signedIn: (session: Session) => void}) {
  const [mode, setMode] = useState(setup ? 'claim' : recovery ? 'reset' : verification ? 'verify' : enrollment ? 'register' : invite ? 'accept' : 'login');
  const [manualCode,setManualCode] = useState('');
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
    if (busy) return;
    const form = new FormData(event.currentTarget);
    const {remember, repeat, ...fields} = Object.fromEntries(form);
    if (mode==='code') {
      setManualCode(String(fields.code));setMode('accept');setError('');
      return;
    }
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
  function change(next:string,bearer=false) {
    setManualCode('');setMode(next); setToken(bearer); setFactorRequired(false); setNotice(''); setError('');
  }
  const ordinary = mode==='login' && !token;
  return <div className="login-gate" data-step={mode}>
    <section className="login-gate__card">
      <header className="login-gate__header"><span className="hy-mark" aria-label="Atlas"><Terminal size={22}/></span>
      <h1 className="login-gate__title">{mode==='code' ? 'Enter invitation code' : mode === 'claim' ? 'Set up Atlas' : mode === 'accept' ? 'Accept invitation' : mode === 'reset' ? 'Reset password' : mode === 'forgot' ? 'Recover your account' : mode==='verify' ? 'Verify your email' : mode==='signup' || mode==='register' ? 'Create your Atlas account' : mode==='options'?'Other sign-in options':token?'Bearer token':factorRequired?'Two-factor challenge':'Sign in'}</h1>
      {mode === 'claim' && <p className="login-gate__sub">Create the first owner account using your setup code.</p>}
      {mode === 'accept' && <p className="login-gate__sub">Choose your username and password to join this workspace.</p>}
      </header>
      {notice && <p role="status">{notice}</p>}
      {mode==='options' ? <section className="login-gate__form">
        <Button className="primary" onClick={()=>change('login',true)}>Use a bearer token</Button>
        <Button onClick={()=>change('code')}>Enter invitation code</Button>
        <Button className="quiet" onClick={()=>change('login')}>Back to sign in</Button>
      </section> :
      <form onSubmit={submit} key={mode+String(token)} className="login-gate__form">
        {mode==='code' ? <Field name="Invitation code"><input type="password" name="code" minLength={20} maxLength={256} required autoComplete="off"/></Field> :
          mode==='verify' ? <p>Confirm this email address for your Atlas account.</p> :
          mode==='signup' ? <Field name="Email address"><input type="email" name="email" required maxLength={254} autoComplete="email"/></Field> :
          mode==='forgot' ? <><Field name="Verified email address"><input type="email" name="email" required maxLength={254} autoComplete="email"/></Field>
            <p className="muted">If the installation has no email relay, contact its owner for a private recovery link.</p></> :
          mode==='reset' ? <>
          <Password label="New password" name="password"/>
          <Password label="Confirm new password" name="repeat"/>
        </> : mode === 'login' && token ? <Field name="Bearer token"><input type="password" name="token" required autoComplete="off"/></Field> : <>
          {mode==='register' && <Field name="Display name"><input name="name" required maxLength={100} autoComplete="name"/></Field>}
          <Field name="Username"><input aria-label="Username" name="login" required autoComplete="username" maxLength={64}/></Field>
          <Password label="Password" name="password" current={mode==='login'}/>
          {(mode==='claim' || mode==='accept') && <Field name={mode === 'claim' ? 'Owner setup code' : 'Invitation code'}><input type="password" name="code" defaultValue={mode === 'accept' ? manualCode || invite : ''} required autoComplete="off"/></Field>}
        </>}
        {mode === 'login' && factorRequired && <Field name="Authenticator or recovery code"><input name="factor" required
          maxLength={32} autoFocus autoComplete="one-time-code"/></Field>}
        {mode === 'login' && <div className="hy-utility">
          <label><input name="remember" type="checkbox"/>Remember me</label>
          {ordinary && <Button disabled={busy} onClick={()=>change('forgot')}>Forgot password?</Button>}
        </div>}
        <ErrorNotice message={error}/>
        <Button className="primary" type="submit" disabled={busy}>{busy ? 'Connecting…' : mode === 'claim' ? 'Create workspace' : mode==='reset' ? 'Reset password' : mode==='verify' ? 'Verify email' : mode==='forgot' ? 'Send recovery link' : mode==='signup' ? 'Send registration link' : mode==='register' ? 'Create account' : mode==='login'?'Sign in':'Continue'}</Button>
        {ordinary && publicRegistration && <Button className="signup" disabled={busy} onClick={()=>change('signup')}>Create account</Button>}
        {ordinary ? <Button className="quiet" disabled={busy} onClick={()=>change('options')}>Other sign-in options</Button> :
          !setup && <Button className="quiet" disabled={busy} onClick={()=>{
            if(recovery) recovered();
            if(verification) verified();
            change('login');
          }}>Back to sign in</Button>}
      </form>}
    </section>
  </div>;
}
