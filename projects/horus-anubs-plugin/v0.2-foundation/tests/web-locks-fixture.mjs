// Test double of the W3C non-waiting exclusive lock contract.
// Does not prove browser implementation, cross-tab or cross-process behavior.
export function makeLockFixture(){
 const held=new Set(), log=[];
 return {log,async request(name,options,callback){
  if(options.mode!=="exclusive"||options.ifAvailable!==true||options.steal)
   throw Error("Unexpected test request");
  log.push(name);
  if(held.has(name))return callback(null);
  held.add(name);
  try{return await callback({name,mode:"exclusive"});}finally{held.delete(name);}
 }};
}
