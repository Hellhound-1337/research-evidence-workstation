"use strict";
for (const [name,target,select,limit] of [
  ["filing","filing_json","filings_source",4500000],
  ["rates","rates_csv","rates_source",200000],
  ["review","session_text","session_source",256000]
]) {
  const el=document.getElementById(name+"_file");
  const status=document.getElementById(name+"_status");
  if (!el || !status) continue;
  let version=0;
  el.addEventListener("change",async ()=>{
    const ticket=++version, file=el.files[0];
    if(!file)return;
    if(file.size>limit){status.textContent="File exceeds local limits. Previous input kept.";return;}
    try{
      const t=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await file.arrayBuffer());
      if(ticket!==version)return;
      document.getElementById(target).value=t;
      document.getElementById(select).value="operator";
      status.textContent="Loaded locally. Choose a cutoff and run or export.";
    }catch(_){if(ticket===version)status.textContent="Invalid UTF-8. Previous input kept.";}
  });
}
