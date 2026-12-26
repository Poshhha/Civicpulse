import React, {useState} from 'react';
import {Link} from 'react-router-dom';
import PublicNavbar from '../../components/layout/PublicNavbar';
import LocationPicker from '../../components/maps/LocationPicker';
import {submitAnonymousComplaint} from '../../api';
import {useI18n} from '../../i18n';
export default function AnonymousReportPage(){
 const {t}=useI18n(); const [location,setLocation]=useState(null); const [result,setResult]=useState(null); const [error,setError]=useState(''); const [busy,setBusy]=useState(false);
 async function submit(e){e.preventDefault();setError('');if(!location?.address || location.latitude==null || location.longitude==null){setError(t('resident.validationLocation'));return;} const fd=new FormData(e.currentTarget); if(!fd.get('image')?.size)fd.delete('image'); for(const k of ['latitude','longitude','address'])fd.set(k,String(location[k])); if(location.region && location.region!=='unknown'){fd.set('region',location.region);if(location.council)fd.set('council',location.council);} setBusy(true);try{setResult(await submitAnonymousComplaint(fd));}catch(err){setError(err.message);}finally{setBusy(false);}}
 return <><PublicNavbar/><main className="cp-card" style={{maxWidth:800,margin:'32px auto',padding:24}}><h1>{t('privacy.anonymous')}</h1><p>{t('privacy.notice')}</p>{error&&<p role="alert">{error}</p>}{result?<section><p>{t('privacy.save')}</p><label>{t('privacy.reference')}<input className="cp-input" readOnly value={result.reference_code}/></label><label>{t('privacy.token')}<input className="cp-input" readOnly value={result.tracking_token}/></label><Link to="/track">{t('privacy.track')}</Link></section>:<form className="cp-form" onSubmit={submit}><label>{t('resident.complaintTitle')}<input className="cp-input" name="title" maxLength={120}/></label><label>{t('resident.complaintDescription')}<textarea className="cp-input" name="description" maxLength={1000}/></label><input type="file" name="image" accept="image/jpeg,image/png,image/webp"/><LocationPicker value={location} onChange={setLocation}/><button className="cp-btn cp-btn-primary" disabled={busy}>{t('privacy.submit')}</button></form>}</main></>;
}
