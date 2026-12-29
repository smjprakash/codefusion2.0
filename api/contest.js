const crypto=require('node:crypto');
const C=require('../server/contest.cjs');
const required=['SUPABASE_URL','SUPABASE_SERVICE_ROLE_KEY','ADMIN_PASSWORD','SESSION_SECRET'];
const sha=s=>crypto.createHash('sha256').update(s).digest('hex');
const safe=(a,b)=>crypto.timingSafeEqual(Buffer.from(sha(a)),Buffer.from(sha(b)));
const cookies=req=>Object.fromEntries(String(req.headers.cookie||'').split(';').filter(x=>x.includes('=')).map(x=>{const i=x.indexOf('=');return [x.slice(0,i).trim(),x.slice(i+1)];}));
const setCookie=(res,name,value,age)=>res.setHeader('Set-Cookie',name+'='+value+'; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age='+age);
const adminSign=s=>crypto.createHmac('sha256',process.env.SESSION_SECRET).update(s).digest('hex');
function adminOK(req){const token=cookies(req).cf_admin||'';const [body,sig]=token.split('.');if(!body||!sig||!safe(adminSign(body),sig))return false;return Number(body)>Date.now();}
async function db(method,query='',body){const base=process.env.SUPABASE_URL.replace(/\/$/,'')+'/rest/v1/codefusion_attempts'+query;const response=await fetch(base,{method,headers:{apikey:process.env.SUPABASE_SERVICE_ROLE_KEY,Authorization:'Bearer '+process.env.SUPABASE_SERVICE_ROLE_KEY,'Content-Type':'application/json',Prefer:'return=representation'},...(body===undefined?{}:{body:JSON.stringify(body)})});if(!response.ok){const err=new Error(response.status===409?'This register number already has an attempt.':'Database request failed. Contact the evaluator.');err.status=response.status===409?409:503;throw err;}return response.json();}
const filter=(k,v)=>k+'=eq.'+encodeURIComponent(v);
async function getAttempt(req){const token=cookies(req).cf_student;if(!token||!/^\w{64}$/.test(token))return null;const rows=await db('GET','?'+filter('token_hash',sha(token))+'&limit=1');return rows[0]||null;}
async function persist(row,s){const changed=await db('PATCH','?'+filter('id',row.id)+'&'+filter('version',row.version),{state:s,status:s.finished?'submitted':'active',score:s.score,submitted_at:s.finished?new Date(s.finishedAt).toISOString():null,version:row.version+1});if(!changed.length){const e=new Error('Another action was saved. Please retry.');e.status=409;throw e;}return changed[0];}
function json(res,status,body){res.status(status).json(body);}
module.exports=async function(req,res){
 res.setHeader('Cache-Control','no-store, private');res.setHeader('X-Content-Type-Options','nosniff');
 if(required.some(k=>!process.env[k])||process.env.ADMIN_PASSWORD.length<24||process.env.SESSION_SECRET.length<32)return json(res,503,{error:'Competition server is not configured. Contact the evaluator.'});
 if(!['GET','POST'].includes(req.method))return json(res,405,{error:'Method not allowed.'});
 if(req.method==='POST'){const origin=req.headers.origin,host=req.headers.host;if(!origin||origin!=='https://'+host)return json(res,403,{error:'Request not allowed.'});}
 try{
 const body=req.method==='POST'?(typeof req.body==='string'?JSON.parse(req.body):req.body||{}):{};
 const action=req.method==='GET'?String(req.query.action||'status'):String(body.action||'');
 if(action==='admin_login'&&req.method==='POST'){if(typeof body.password!=='string'||body.password.length>512||!safe(body.password,process.env.ADMIN_PASSWORD))return json(res,401,{error:'Invalid admin credentials.'});const exp=String(Date.now()+8*3600000);setCookie(res,'cf_admin',exp+'.'+adminSign(exp),28800);return json(res,200,{ok:true});}
 if(action.startsWith('admin_')){
  if(!adminOK(req))return json(res,401,{error:'Administrator login required.'});
  if(action==='admin_logout'&&req.method==='POST'){setCookie(res,'cf_admin','',0);return json(res,200,{ok:true});}
  if(action==='admin_list'&&req.method==='GET'){const rows=await db('GET','?select=id,student,status,score,qualified,state,version,created_at,submitted_at&order=created_at.desc&limit=1000');const items=[];for(const r of rows){let s=r.state;if(C.expire(s)){try{await persist(r,s);}catch{continue;}}items.push({id:r.id,student:r.student,status:s.finished?'submitted':'active',score:s.finished?s.score:null,qualified:r.qualified,responses:s.responses,logs:s.logs,submittedAt:s.finished?new Date(s.finishedAt).toISOString():null});}return json(res,200,{items,max:C.questions.reduce((a,q)=>a+q.marks,0)});}
  if(action==='admin_qualify'&&req.method==='POST'){if(typeof body.id!=='string'||!/^[0-9a-f-]{36}$/.test(body.id)||typeof body.qualified!=='boolean')return json(res,400,{error:'Invalid selection.'});const rows=await db('PATCH','?'+filter('id',body.id)+'&status=eq.submitted',{qualified:body.qualified});return json(res,rows.length?200:404,{ok:!!rows.length});}
  return json(res,400,{error:'Unknown admin action.'});
 }
 if(action==='start'&&req.method==='POST'){
  if(process.env.STAGE1_OPEN==='false')return json(res,403,{error:'Stage 1 registration is closed.'});
  let row=await getAttempt(req);if(row){const s=row.state;if(C.expire(s))await persist(row,s);return json(res,200,C.publicView(s));}
  const student=C.validateStudent(body.student||{}),token=crypto.randomBytes(32).toString('hex'),s=C.initial(student);
  await db('POST','',{id:crypto.randomUUID(),register_no:student.register,token_hash:sha(token),student,state:s,status:'active',score:0});
  setCookie(res,'cf_student',token,60*60*24*30);return json(res,200,C.publicView(s));
 }
 const row=await getAttempt(req);
 if(!row)return json(res,200,{status:'unregistered'});
 const s=row.state;
 if(action==='status'&&req.method==='GET'){if(C.expire(s))await persist(row,s);return json(res,200,C.publicView(s));}
 if(action==='event'&&req.method==='POST'){if(!Number.isInteger(body.index)||body.index!==s.index)return json(res,409,{error:'Question changed. Refresh the question.'});C.update(s,body.event,body.data||{});await persist(row,s);return json(res,200,C.publicView(s));}
 return json(res,400,{error:'Unknown action.'});
 }catch(err){return json(res,err.status||400,{error:err.message||'Unable to complete the request.'});}
};
