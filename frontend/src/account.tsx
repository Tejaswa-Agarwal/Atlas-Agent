import {createPortal} from 'react-dom';
import {SettingsHost} from './shell';
import {useContext, useState, type ReactNode} from 'react';
import {KeyRound, Laptop, Link2, Mail, Shield, Settings2, UserRound} from 'lucide-react';
import {query, errorText, type Api, type User} from './api';
import {SectionPicker, Button, ErrorNotice, Field, Modal} from './components';
import {ActionForm, ResourceStatus, Screen, useResource, type Resource} from './management';
import {DiscordAccountLink} from './operations';

const sections = [
  ['profile','Profile',UserRound], ['account','Account',Mail], ['security','Security',KeyRound],
  ['sessions','Sessions and devices',Laptop], ['preferences','Preferences',Settings2],
  ['privacy','Privacy and data',Shield], ['connected','Connected accounts',Link2],
] as const;

type Profile = {name:string;login:string | null;role:User['role'];has_avatar:boolean};
type Session = {id:string;device:string;issued_at:number | null;expires:number;current:boolean};
const formatTime = (stamp:number) => new Date(stamp*1000).toLocaleString();

export function AccountSettings({api,user,section,signedOut,preferences}: {
  api:Api;user:User;section:string;signedOut:() => void;preferences:ReactNode;
}) {
  const active = sections.find(([id])=>id===section)?.[0] ?? 'profile';
  const factor = useResource<{enabled:boolean;available:boolean}>(api,active==='security' ? 'account/factor' : '');
  const profile = useResource<Profile>(api,active==='profile' || active==='security' || active==='preferences' ? 'account' : '');
  const [error,setError] = useState('');
  const [profileSaved,setProfileSaved] = useState(false);
  async function logout() {
    try {await api('browser/logout','POST');signedOut();}
    catch (failure) {setError(errorText(failure));}
  }
  const host = useContext(SettingsHost);
  const navigation = <nav className="personal-settings-nav" aria-label="Personal settings">
        {sections.map(([id,label,Icon])=><a key={id} href={'#account'+query({section:id})}
          aria-current={active===id ? 'page' : undefined}><Icon size={17} aria-hidden="true"/>{label}</a>)}
        <a href="#agents"><Settings2 size={17}/>Assistant</a>
        <a href="#memory"><Link2 size={17}/>Memory</a>
      </nav>;
  return <Screen title="Account Settings"  action={<Button onClick={() => void logout()}>Sign out</Button>}>
    <ErrorNotice message={error}/>
    <div className={host ? "personal-settings in-panel" : "personal-settings"}>
      {host ? createPortal(navigation,host) : <><SectionPicker label="Personal settings" page="account" active={active}
        items={sections.map(([id,label])=>({id,label}))}/>{navigation}</>}
      <div className="personal-settings-content" data-section={active} key={active}>
        {active==='profile' && <><ResourceStatus resource={profile}/>{profile.value && <ProfileForm
          key={JSON.stringify(profile.value)} api={api} value={profile.value}
          saved={profileSaved} reload={() => {setProfileSaved(true);profile.reload();}}/>}{profile.value && <Avatar api={api} available={profile.value.has_avatar} reload={profile.reload}/>}</>}
        {active==='account' && <EmailSettings api={api}/>}
        {active==='security' && <><ResourceStatus resource={profile}/>{profile.value && <section className="policy-panel">
          <h2>Change password</h2>
          {profile.value.login ? <ActionForm action="Change password" onSubmit={async form=>{
            if (form.get('password')!==form.get('repeat')) throw new Error('The new passwords must match.');
            await api('account/password','PUT',{current:form.get('current'),password:form.get('password')});signedOut();
          }}>
            <p className="muted">Changing your password signs you out of all browser sessions.</p>
            <Field name="Current password"><input name="current" type="password" autoComplete="current-password" required maxLength={256}/></Field>
            <Field name="New password"><input name="password" type="password" autoComplete="new-password" required minLength={12} maxLength={256}/></Field>
            <Field name="Confirm new password"><input name="repeat" type="password" autoComplete="new-password" required minLength={12} maxLength={256}/></Field>
          </ActionForm> : <p className="muted">This account signs in with a bearer token.</p>}
        </section>}{profile.value?.login && <TwoFactor api={api} status={factor}/>}{profile.value && factor.value && <Ownership api={api} requiresCode={factor.value.enabled} profile={profile.value} signedOut={signedOut}/>}</>}
        {active==='sessions' && <BrowserSessions api={api} signedOut={signedOut}/>}
        {active==='preferences' && <div className="appearance-layout">
          <div className="phone-preferences">
            <a className="setting-link" href="#account?section=profile"><UserRound/><span>{profile.value?.name ?? 'Profile'}<small>Profile and account</small></span></a>
          </div>
          <div>{preferences}
            <nav className="phone-preferences" aria-label="Settings shortcuts">
              <details>
                <summary className="setting-link"><Settings2/><span>Assistant &amp; memory<small>Behavior and saved context</small></span></summary>
                <a className="setting-link" href="#agents">Assistant preferences</a>
                <a className="setting-link" href="#memory">Memory</a>
                <a className="setting-link" href="#agent-directory">Assistant directory</a>
              </details>
              <a className="setting-link" href="#account?section=security"><Shield/><span>Security &amp; devices<small>Password, 2FA and sessions</small></span></a>
              <a className="setting-link" href="#account?section=connected"><Link2/><span>Connected accounts<small>Manage linked services</small></span></a>
              <a className="setting-link" href="#account?section=privacy"><KeyRound/><span>Privacy &amp; data<small>Export or delete account</small></span></a>
            </nav>
            <h2>Assistant preferences</h2>
            <a className="setting-link" href="#agents"><Settings2/>Behavior and instructions</a>
            <a className="setting-link" href="#memory"><Link2/>Memory</a>
            <a className="setting-link" href="#agent-directory"><UserRound/>Assistant directory</a>
          </div>
          <aside>
            <ResourceStatus resource={profile}/>
            <a className="setting-link profile-summary" href="#account?section=profile"><UserRound/>{profile.value?.name ?? 'Profile'}</a>
            <a className="setting-link" href="#account?section=security"><KeyRound/>Password and two-factor authentication</a>
            <a className="setting-link" href="#account?section=sessions"><Laptop/>Active sessions</a>
            <a className="setting-link" href="#account?section=connected"><Link2/>Connected accounts</a>
            <a className="setting-link" href="#account?section=privacy"><Shield/>Privacy and data</a>
          </aside>
          <a href="/dashboard/next/licenses/clawui.txt">Third-party licence</a>
        </div>}
        {active==='privacy' && <PrivacySettings api={api} user={user} signedOut={signedOut}/>}
        {active==='connected' && <DiscordAccountLink api={api} user={user}/>}
      </div>
    </div>
  </Screen>;
}

function ProfileForm({api,value,reload,saved}:{api:Api;value:Profile;reload:()=>void;saved:boolean}) {
  const [login,setLogin] = useState(value.login ?? '');
  const changedLogin = value.login!==null && login.trim()!==value.login;
  return <section className="policy-panel">
    <h2>Profile</h2>
    <p className="muted">Your display name appears in shared workspaces.</p>
    <ActionForm action="Save profile" onSubmit={async form=>{
      await api('account','PUT',{name:form.get('name'),...(changedLogin ? {login,password:form.get('password')} : {})});
      reload();
    }}>
      <Field name="Display name"><input name="name" defaultValue={value.name} required maxLength={100}/></Field>
      {value.login!==null && <Field name="Username"><input value={login} onChange={event=>setLogin(event.target.value)}
        autoComplete="username" required minLength={3} maxLength={64}/></Field>}
      {changedLogin && <Field name="Current password"><input name="password" type="password"
        autoComplete="current-password" required maxLength={256}/></Field>}
      {saved && <p role="status">Profile saved.</p>}
    </ActionForm>
  </section>;
}

function BrowserSessions({api,signedOut}:{api:Api;signedOut:()=>void}) {
  const sessions = useResource<Session[]>(api,'account/sessions');
  const [selection,setSelection] = useState<string>();
  return <section className="policy-panel">
    <h2>Sessions and devices</h2>
    <ResourceStatus resource={sessions}/>
    {sessions.value && <>
      <ul className="device-list">
        {sessions.value.map(item=><li className="note-row" key={item.id}>
          <div><strong>{item.device}{item.current ? ' · This session' : ''}</strong>
            <small>Expires {formatTime(item.expires)}</small>
            {item.issued_at && <small>Signed in {formatTime(item.issued_at)}</small>}</div>
          {!item.current && <Button onClick={()=>setSelection(item.id)} aria-label={'Sign out '+item.device}>Sign out</Button>}
        </li>)}
      </ul>
      <Button onClick={()=>setSelection('all')}>Sign out all devices</Button>
    </>}
    {selection && <Modal title={selection==='all' ? 'Sign out all devices' : 'Sign out this device'} close={()=>setSelection(undefined)}>
      <ActionForm action="Confirm sign out" onSubmit={async ()=>{
        const result=await api<{signed_out:boolean}>('account/sessions'+(selection==='all' ? '' : '/'+selection),'DELETE',{confirm:true});
        if (result.signed_out) signedOut();
        else {setSelection(undefined);sessions.reload();}
      }}>
        <p>{selection==='all' ? 'All browser sessions, including this one, will end.' : 'This browser session will end immediately.'}</p>
      </ActionForm>
    </Modal>}
  </section>;
}

function EmailSettings({api}:{api:Api}) {
  const email=useResource<{email:string | null;pending:string | null;available:boolean}>(api,'account/email');
  return <section className="policy-panel">
    <h2>Email address</h2>
    <ResourceStatus resource={email}/>
    {email.value && <>
      <p>{email.value.email ? 'Verified address · '+email.value.email : 'No verified email address'}</p>
      {email.value.pending && <p role="status">Check {email.value.pending} for a verification link.</p>}
      {email.value.available ? <ActionForm action="Send verification link" onSubmit={async form=>{
        await api('account/email','PUT',{email:form.get('email'),password:form.get('password')});email.reload();
      }}>
        <Field name="New email address"><input type="email" name="email" required maxLength={254} autoComplete="email"/></Field>
        <Field name="Current password"><input type="password" name="password" required maxLength={256} autoComplete="current-password"/></Field>
      </ActionForm> : <p className="muted">A password account and a configured installation email relay are required.</p>}
    </>}
  </section>;
}

function TwoFactor({api,status}:{api:Api;status:Resource<{enabled:boolean;available:boolean}>}) {
  const [secret,setSecret]=useState('');
  const [codes,setCodes]=useState<string[]>([]);
  const [disabling,setDisabling]=useState(false);
  return <section className="policy-panel">
    <h2>Two-factor authentication</h2>
    <ResourceStatus resource={status}/>
    {codes.length ? <>
      <p role="status">Two-factor authentication is on. Store these one-time recovery codes in a safe place.</p>
      <pre aria-label="Recovery codes">{codes.join('\n')}</pre><Button onClick={()=>setCodes([])}>Done</Button>
    </> : status.value?.enabled ? <>
      <p className="muted">Sign-in requires your authenticator or an unused recovery code.</p>
      <Button onClick={()=>setDisabling(true)}>Disable two-factor authentication</Button>
    </> : status.value?.available && (secret ? <ActionForm action="Enable two-factor authentication" onSubmit={async form=>{
      const result=await api<{recovery_codes:string[]}>('account/factor/enable','POST',Object.fromEntries(form));
      setSecret('');setCodes(result.recovery_codes);status.reload();
    }}>
      <p>In an authenticator app, add a time-based entry named Atlas and enter this setup key.</p>
      <Field name="Setup key"><input readOnly value={secret} onFocus={event=>event.currentTarget.select()}/></Field>
      <Field name="Current password"><input name="password" type="password" autoComplete="current-password" required/></Field>
      <Field name="Authenticator code"><input name="code" inputMode="numeric" autoComplete="one-time-code" required pattern="[0-9]{6}"/></Field>
    </ActionForm> : <ActionForm action="Set up two-factor authentication" onSubmit={async form=>{
      const result=await api<{secret:string}>('account/factor/setup','POST',Object.fromEntries(form));setSecret(result.secret);
    }}>
      <Field name="Password for two-factor setup"><input name="password" type="password" autoComplete="current-password" required/></Field>
    </ActionForm>)}
    {disabling && <Modal title="Disable two-factor authentication" close={()=>setDisabling(false)}>
      <ActionForm action="Confirm disable" onSubmit={async form=>{
        await api('account/factor','DELETE',Object.fromEntries(form));setDisabling(false);status.reload();
      }}>
        <Field name="Current password"><input name="password" type="password" autoComplete="current-password" required/></Field>
        <Field name="Authenticator or recovery code"><input name="code" autoComplete="one-time-code" required/></Field>
      </ActionForm>
    </Modal>}
  </section>;
}


function Avatar({api,available,reload}:{api:Api;available:boolean;reload:()=>void}) {
  const [revision,setRevision]=useState(0);
  const [error,setError]=useState('');
  return <section className="policy-panel">
    <h2>Profile picture</h2>
    {available && <img className="profile-avatar" src={'/v1/account/avatar?v='+revision} alt="Your profile picture"/>}
    <Field name="Upload profile picture"><input type="file" accept="image/png,image/jpeg,image/webp" onChange={async event=>{
      const file=event.target.files?.[0];
      if (!file) return;
      event.target.value='';setError('');
      try {await api('account/avatar','PUT',file);setRevision(value=>value+1);reload();}
      catch (failure) {setError(errorText(failure));}
    }}/></Field>
    {available && <Button onClick={async ()=>{
      setError('');
      try {await api('account/avatar','DELETE',{confirm:true});reload();}
      catch (failure) {setError(errorText(failure));}
    }}>Remove profile picture</Button>}
    <ErrorNotice message={error}/>
  </section>;
}

function PrivacySettings({api,user,signedOut}:{api:Api;user:User;signedOut:()=>void}) {
  const [deleting,setDeleting]=useState(false);
  const credentials=useResource<{enabled:boolean;available:boolean}>(api,'account/factor');
  return <section className="policy-panel">
    <h2>Personal data</h2>
    <p className="muted">Download your private conversations, memories, files and account profile in a ZIP archive.</p>
    <a className="button primary" href="/v1/account/export" download>Download personal archive</a>
    {user.role!=='owner' && credentials.value?.available && <div className="command-row">
      <Button className="danger" onClick={()=>setDeleting(true)}>Delete account</Button>
    </div>}
    {deleting && <Modal title="Delete your account" close={()=>setDeleting(false)}>
      <ActionForm action="Delete account permanently" onSubmit={async form=>{
        await api('account','DELETE',{...Object.fromEntries(form),confirm:true});signedOut();
      }}>
        <p>Download your archive first. Deletion ends access and removes private conversations, memories, and files. Shared project content remains.</p>
        <Field name="Current password"><input name="password" type="password" autoComplete="current-password" required/></Field>
        {credentials.value?.enabled && <Field name="Authenticator or recovery code"><input name="factor"
          autoComplete="one-time-code" required/></Field>}
      </ActionForm>
    </Modal>}
  </section>;
}

function Ownership({api,profile,signedOut,requiresCode}:{api:Api;requiresCode:boolean;profile:Profile;signedOut:()=>void}) {
  const owner = profile.role==='owner';
  const offer = useResource<{pending:boolean;login?:string;expires?:number}>(api,'account/ownership');
  if (!offer.value) return <ResourceStatus resource={offer}/>;
  if (!owner && !offer.value.pending) return null;
  return <section className="policy-panel">
    <details className="disclosure" open={offer.value.pending || undefined}><summary>Transfer ownership</summary><div>
    <p>The recipient gains full control of Atlas. The previous owner becomes a member.
      Both accounts will be signed out, their Discord links removed and their API tokens revoked.
      The original deployment token will stop working. The recipient’s schedules will be disabled for review.</p>
    {owner && !profile.login && <p>This account has no password. Export your data before transferring. You will lose access to this account.</p>}
    {offer.value.pending && <p role="status">Ownership offered to {offer.value.login} until {formatTime(offer.value.expires!)}.
      {owner && ' Keep this session open. Ask the recipient to open Account Settings → Security.'}</p>}
    {!offer.value.pending && <p>Choose an active account by its exact username. The recipient has 15 minutes to accept.</p>}
    {(!owner || !offer.value.pending) && <ActionForm action={owner?'Offer ownership':'Accept ownership'} onSubmit={async form=>{
      const proof={confirm:true,password:form.get('password'),code:form.get('code') ?? ''};
      if (owner) {
        await api('account/ownership','POST',{...proof,login:form.get('login')});
        offer.reload();
      } else {
        await api('account/ownership/accept','POST',proof);
        signedOut();
      }
    }}>
      {owner && <Field name="Recipient username"><input name="login" maxLength={64} autoComplete="off" required/></Field>}
      <Field name={profile.login?'Confirm account password':'Deployment token'}>
        <input name="password" type="password" autoComplete="current-password" required/>
      </Field>
      {requiresCode && <Field name="Transfer authenticator or recovery code"><input name="code" autoComplete="one-time-code" required/></Field>}
      <label><input type="checkbox" required/> I understand the access changes</label>
    </ActionForm>}
    {offer.value.pending && <ActionForm action={owner?'Cancel transfer':'Decline transfer'} onSubmit={async()=>{
      await api('account/ownership','DELETE',{confirm:true});
      offer.reload();
    }}><></></ActionForm>}
    </div></details>
  </section>;
}
