// L2 reader. The two transports share the upstream tool schema and dispatch.
// No model-generated tool name, arbitrary arguments, grants, or writes.
import {readFileSync} from 'node:fs';
import {resolve,join} from 'node:path';
import {pathToFileURL} from 'node:url';

const root=resolve(process.argv[2] || '.');
const local=file=>import(pathToFileURL(join(root,file)).href);
const sdk=file=>local('node_modules/@modelcontextprotocol/sdk/dist/esm/'+file+'.js');
const {Client}=await sdk('client/index');
const {buildId}=await local('dist/protocol.js');
if(buildId!=='M5.6-p0-20261228.1')throw Error('Review MCP build before use');
const client=new Client({name:'stellar-steward-reader',version:'1.0.0'});
const mode=process.argv[3];
if(!['discover','live','replay','receipts'].includes(mode))throw Error('choose discover, live, replay or receipts');
const input=mode==='discover'?{}:JSON.parse(readFileSync(0,'utf8'));
let lite,server,current;
const reads=[];
const selector='ai_player_get_economy';
const scope={session_id:input.session_id,player_id:input.player_id};

async function connect() {
  if(mode!=='replay'){
    const {StdioClientTransport}=await sdk('client/stdio');
    const env={STELLARIS_AI_TOOL_MODE:'full'};
    return client.connect(new StdioClientTransport({command:process.execPath,
      args:[join(root,'dist/index.js')],cwd:root,env,stderr:'ignore'}));
  }
  const {InMemoryTransport}=await sdk('inMemory');
  const {McpServer}=await sdk('server/mcp');
  const {registerTools}=await local('dist/tools.js');
  const {LiteRuntime}=await local('dist/lite.js');
  const settings={toolMode:'full',logEnabled:false};
  lite=new LiteRuntime(settings);
  server=new McpServer({name:'steward-lab',version:'1.0.0'});
  const pipe={async request(method,args){
    if(args.changesState||!['get_session','get_economy'].includes(method))throw Error('non-observation');
    reads.push(method);
    const table=method==='get_session'?{mode:'singleplayer',is_multiplayer:false,
       is_human_controlled:false,writes_allowed:false,writer_resumed:false}:current.data;
    return {protocol_version:1,request_id:'lab'+reads.length,...scope,status:'ok',
      game_date:current.date,revision:current.revision,country_id:input.country_id,
      data:{...table,build_id:buildId,session_generation:'1'}};
  }};
  registerTools(server,pipe,settings,lite);
  const [a,b]=InMemoryTransport.createLinkedPair();
  await Promise.all([server.connect(a),client.connect(b)]);
}

try {
  if(mode==='receipts'){
    const {receiptFacts}=await local('dist/brief-receipt.js');
    const facts=input.map(row=>{
      if(!row.operation || typeof row.operation!=='string'||row.reply.status!=='ok'||
         row.reply.country_id!==row.country||row.reply.session_id!==row.session||
         row.reply.player_id!==row.player||row.reply.data.build_id!==buildId||
         row.reply.data.operations?.filter(x=>x.operation_id===row.operation).length!==1)
          throw Error('order evidence incomplete');
      return receiptFacts(row.reply,row.operation);
    });
    process.stdout.write(JSON.stringify({mode,build:buildId,tool:'receiptFacts',reads,facts}));
  } else {
    await connect();
    const {tools}=await client.listTools();
    const t=tools.find(k=>k.name===selector);
    if(!t || t.annotations?.readOnlyHint!==true) throw Error('unrecognized economy tool or permission');
    const report={mode,build:buildId,count:tools.length,tool:t.name,reads,frames:[]};
    async function inspect(name) {
      if(!tools.find(k=>k.name===name)?.annotations?.readOnlyHint)throw Error('missing read permission');
      const args=name==='ai_player_get_session'?{}:scope;
      const response=await client.callTool({name,arguments:args});
      const r=response.structuredContent;
      if(response.isError || r?.status!=='ok' || r.result_scope!=='singleplayer' ||
         r.session_id!==scope.session_id || r.player_id!==scope.player_id ||
         r.country_id!==input.country_id || r.data?.build_id!==buildId ||
         r.data?.is_human_controlled!==false)throw Error('expected independent AI observer');
      return r;
    }
    if(mode!=='discover'){
      if(!scope.session_id||!scope.player_id||!Number.isSafeInteger(input.country_id)||input.country_id<0)
        throw Error('explicit prior observation binding required');
      for (const entry of mode==='replay'?input.frames:[null]){
        current=entry;
        if(mode==='live'){
          report.session=await inspect('ai_player_get_session');
          if(report.session.data.writer_resumed===true) {
            const prior=report.session;
            report.session=await inspect('ai_player_get_session');
            if(prior.data.operation_count!==0 || prior.data.more_operations!==false ||
               prior.data.session_generation!==report.session.data.session_generation ||
               prior.game_date!==report.session.game_date || prior.revision!==report.session.revision)
              throw Error('unstable session after reconnect');
            report.reconnected=true;
          }
          report.identity=await inspect('ai_player_get_identity');
        }
        const response=await client.callTool({name:selector,arguments:{...scope,view:'records'}});
        const result=response.structuredContent;
        if(response.isError || !result || result.status!=='ok')
          throw Error('economy observation unavailable: '+(result?.status || 'invalid response'));
        if(result.session_id!==scope.session_id || result.player_id!==scope.player_id ||
           result.country_id!==input.country_id || result.result_scope!=='singleplayer' ||
           (current && current.data.country_id!==input.country_id) ||
           (result.data && 'country_id' in result.data && result.data.country_id!==input.country_id) ||
           result.data?.build_id!==buildId || result.mixed_dates || result.data?.mixed_dates)
           throw Error('unexpected session, build, country or date');
        if(mode==='live')report.after=await inspect('ai_player_get_session');
        report.frames.push(result);
      }
    }
    process.stdout.write(JSON.stringify(report));
  }
} finally {
  lite?.close();
  await Promise.all([client.close(),server?.close()]);
}
