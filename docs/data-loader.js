/* The same versioned JS files serve HTTPS, localhost and direct file:// browsing. */
window.SiteData=(()=>{
  const pending=new Map();
  let tocTask;
  function normalize(data){
    if(typeof data==='string')return data.replace(/^1\/0([258])$/, '1/$1');
    if(data&&typeof data==='object')for(const key of Object.keys(data))data[key]=normalize(data[key]);
    return data;
  }
  function script(path,revision){
    const cacheKey=path+'?v='+revision;
    if(pending.has(cacheKey))return pending.get(cacheKey);
    const task=new Promise((resolve,reject)=>{
      const tag=document.createElement('script');
      tag.src=path+'?v='+encodeURIComponent(revision);
      if(window.DATA_SHARDS)delete window.DATA_SHARDS[path];
      const timer=setTimeout(()=>finish(Error('Loading timed out: '+path)),30000);
      function finish(error){
        clearTimeout(timer);tag.remove();
        const data=window.DATA_SHARDS?.[path];
        if(error||!data)reject(error||Error('Missing data: '+path));else resolve(normalize(data));
      }
      tag.onload=()=>finish();tag.onerror=()=>finish(Error('Cannot load: '+path));
      document.head.append(tag);
    }).catch(error=>{pending.delete(cacheKey);throw error});
    pending.set(cacheKey,task);return task;
  }
  function toc(){
    return tocTask||(tocTask=script('toc.js',Date.now()).then(data=>{
      if(data.version!==4)throw Error('Unsupported TOC version');return data;
    }).catch(error=>{tocTask=null;throw error}));
  }
  function load(path){
    if(path==='toc.js')return toc();
    return toc().then(data=>{
      const revision=data.revisions[path];
      if(!revision)throw Error('Unknown shard: '+path);
      return script(path,revision);
    });
  }
  const datasets=new Map();
  async function open(kind){
    if(datasets.has(kind))return datasets.get(kind);
    const manifest=await toc();
    if(datasets.has(kind))return datasets.get(kind);
    let data;
    if(kind==='catalog'){
      const byId=new Map();
      for(const part of manifest.catalog)for(const id of part.keys)byId.set(id,{id,name:'',properties:{},images:[],_shard:part.data});
      data={generated_at:manifest.generated_at,facets:manifest.facets.catalog,products:manifest.product_order.map(id=>byId.get(id)).filter(Boolean)};
      data.byId=byId;
    }else{
      const runs=manifest.runs.map(run=>({...run,entries:Array.from({length:run.entry_count},(_,order)=>({name:'',fields:[],images:{},_runKey:run._key,_entryOrder:order}))}));
      const byKey=new Map(runs.map(run=>[run._key,run]));
      for(const part of manifest.updates)for(const [runKey,ranges] of Object.entries(part.runs))for(const [first,last] of ranges)for(let order=first;order<=last;order++)byKey.get(runKey).entries[order]._shard=part.data;
      data={updates:runs,facets:manifest.facets.updates,byKey};
    }
    datasets.set(kind,data);return data;
  }
  async function bundle(path,kind){
    const data=await open(kind),full=await load(path);
    if(kind==='catalog'){
      for(const [id,product] of Object.entries(full.items)){
        const target=data.byId.get(id);if(target){Object.assign(target,product);delete target._shard}
      }
    }else{
      for(const record of Object.values(full.items)){
        const target=data.byKey.get(record.run)?.entries[record.order];
        if(target){Object.assign(target,record.entry);target.brand=record.entry.brand||record.brand||'';delete target._shard}
      }
    }
  }
  async function hydrate(items){
    await Promise.all([...new Set(items.map(item=>item._shard).filter(Boolean))].map(path=>bundle(path,'catalog')));
  }
  async function hydrateUpdates(items){
    await Promise.all([...new Set(items.map(item=>item._shard).filter(Boolean))].map(path=>bundle(path,'updates')));
  }
  async function ensureAll(kind){
    const manifest=await toc();
    await Promise.all(manifest[kind].map(part=>bundle(part.data,kind)));
  }
  // Cached older HTML expects complete records from this former API; no index files are used.
  async function index(kind){const data=await open(kind);await ensureAll(kind);return data}
  return {load,open,hydrate,hydrateUpdates,ensureAll,index};
})();
