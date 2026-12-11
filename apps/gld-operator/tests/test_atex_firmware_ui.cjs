// Inert DOM/bridge mocks only. No serial ports, sockets, or flash operations.
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const assert = require('assert/strict');
const root = path.resolve(__dirname, '../../..');
const html = fs.readFileSync(path.join(root, 'apps/gld-operator/index.html'), 'utf8');
assert.match(html, /id="firmwareResetNvs" type="checkbox"/);
assert.doesNotMatch(html, /id="firmwareBenchConfirm"/);
const source = fs.readFileSync(path.join(root, 'apps/gld-operator/js/firmware.js'), 'utf8')
  .replace(/^import .*\r?\n/gm, '').replace(/\bexport /g, '');
function element() { return {value:'',checked:false,disabled:false,hidden:false,textContent:'',dataset:{},
  classList:{toggle(){},add(){},remove(){}},setAttribute(){},focus(){},replaceChildren(){},addEventListener(){}}; }
async function run() {
  const nodes = new Proxy({}, {get(o,k){return o[k] ||= element();}});
  let uploadDialogOpen = true;
  nodes.firmwareUploadDialog.classList.toggle = (name, open) => { if (name === 'open') uploadDialogOpen = open; };
  nodes.firmwareUploadEnv.value = 'gld_atex';
  nodes.firmwareUploadPort.value = 'COM999';
  const state = {activeSlot:1, bridgeAvailable:true, connected:true};
  let model = 1, packageValid = true, infoBoard = 'GLD ATEX MotherBoardGLDVer2', nonceBoard = infoBoard, statusProfile = 'profile-1';
  let lastCommand = '', commandWrites = [], packageGets = 0, posts = 0;
  const benchEnv = (model) => `gld_atex_model_${model}_running_dataset_candidate`;
  let benchUpload = false, nativeUpload = false, uploadPort = 'COM999', benchRequest, benchCommandsAtFlash, nativeRequest, nativeCommandsAtFlash;
  let benchDeviceReadable = false, benchHasFlashed = false, recover = false, recoveryPrompts = 0, pendingBootTimeout = false;
  let quarantined = false, reconnectCount = 0, preserveStreamOnReconnect = false;
  let stream = 'stream-one', changeAt = '', infoStatusChecks = 0, allStatusChecks = 0, nonceVersion = '0.8.30', wrongNonce = false, clock = 0;
  const ctx = vm.createContext({Map, Uint8Array, crypto:{getRandomValues(a){a.fill(0xab);return a;}},
    Date:{now:()=>clock},setTimeout(fn,ms){clock+=ms;fn();}, Option:class{}, state, $:id=>nodes[id], elements:{portSelect:element()},
    appendLog(){}, switchTab(){}, showBanner(){}, getField:()=> '1001', requireUnlock:async()=>true,
    showConfirm:async(message)=>{ assert.match(message,/COM7.*GLD4 ID 1001/); recoveryPrompts++; return recover; },
    holdGld4UploadSerial:async()=>()=>{},
    connectBridgeSerialOnly:async()=>{
      if (quarantined) {
        reconnectCount++;
        if (!preserveStreamOnReconnect) stream = `fresh-stream-${reconnectCount}`;
        quarantined = false;
      }
      return true;
    }, connectSerial:async()=>{}, disconnectSerial:async()=>{}, updateSelectedPortDetail(){},
    bridgeFetch:async(url,options)=>{
      if (url.startsWith('/api/firmware/package')) {
        packageGets++;
        if (!packageValid) throw Error('validator rejected');
        const benchMatch = /env=(gld_atex_model_([123])_running_dataset_candidate)$/.exec(url);
        if (benchMatch) {
          const sha256 = 'a'.repeat(64);
          return {manifest:{environment:benchMatch[1], schemaVersion:2, packageType:'pertamina-gld-prebuilt-firmware',
            firmwareVersion:'0.8.30', deviceId:'ANY', chip:'esp32s3',
            flashFiles:[{path:'firmware.bin',offset:'0x00010000',sha256}]},
            packageFiles:{'firmware.bin':'synthetic'}, gld4BenchEvidence:{profileId:`profile-${benchMatch[2]}`,sha256}};
        }
        const env = `gld_atex_model_${model}_dataset_workflow_wifi`, hash='a'.repeat(64);
        return {manifest:{environment:env, firmwareVersion:'0.8.30', deviceId:'ANY', boardProfile:'GLD ATEX MotherBoardGLDVer2 / GPIO7 fan',
          capabilities:{nativeSerial:true,datasetWifi:true},flashFiles:[{path:'firmware.bin',sha256:hash}]},
          packageFiles:{'firmware.bin':'synthetic'}, atexEvidence:{environment:env,model,profileId:`profile-${model}`,firmwareSha256:hash,boardProfile:'GLD ATEX MotherBoardGLDVer2 / GPIO7 fan'}};
      }
      if (url.startsWith('/api/serial/status')) {
        if (++allStatusChecks === 2 && changeAt === 'before-challenge') stream='stream-two';
        if (lastCommand === 'GET_INFO' && ++infoStatusChecks === 3 && changeAt === 'between-info-status') stream='stream-two';
        return {connected:true,port:uploadPort,telemetryStream:stream};
      }
      if (url.startsWith('/api/serial/recent')) {
        if (!url.includes('&after=')) return {sequence:100};
        if (benchUpload && !benchDeviceReadable && !benchHasFlashed) return {lines:[]};
        if (lastCommand==='GET_STATUS') {
          return {lines:[{sequence:101,line:'GLD_STATUS_JSON '+JSON.stringify({power:{mode:'24v',externalPower:true},model:{activeNullingProfileId:1}})}]};
        }
        const info = lastCommand==='GET_INFO';
        const request = info ? null : JSON.parse(lastCommand.slice('GET_ATEX_IDENTITY_JSON '.length));
        const data=info ? {deviceId:benchUpload?'1002':'1001',firmwareVersion:'0.8.30',boardProfile:infoBoard}
          : {nonce:wrongNonce?'0'.repeat(32):request.nonce,deviceId:'1001',boardProfile:nonceBoard,modelProfileId:statusProfile,firmwareVersion:nonceVersion};
        return {lines:[{sequence:101,line:`${info?'GLD_INFO_JSON':'GLD_ATEX_IDENTITY_JSON'} ${JSON.stringify(data)}`} ]};
      }
      if (url === '/api/serial/atex-identity') {
        const body=JSON.parse(options.body);
        assert.equal(body.targetDeviceId, benchUpload ? '1002' : '1001', 'nonce must target the actual post-flash ID');
        commandWrites.push('LEASED_NONCE');
        if (quarantined) throw Error('ATEX upload held: previous identity outcome unknown; reconnect');
        if (pendingBootTimeout) {
          pendingBootTimeout=false;
          quarantined=true;
          throw Error('ATEX upload held: nonce identity response timed out');
        }
        if (wrongNonce) throw Error('ATEX nonce identity response timed out');
        if (changeAt==='before-challenge' || changeAt==='after-status-write') stream='stream-two';
        return {ok:true,telemetryStream:stream,identity:{nonce:'ab'.repeat(16),deviceId:benchUpload?'1002':'1001',boardProfile:nonceBoard,modelProfileId:statusProfile,firmwareVersion:nonceVersion}};
      }
      if (url === '/api/serial/write') {
        lastCommand=JSON.parse(options.body).line; commandWrites.push(lastCommand);
        if(lastCommand==='GET_INFO') {infoStatusChecks=0; if(changeAt==='after-info-write') stream='stream-two';}
        if(lastCommand.startsWith('GET_ATEX_IDENTITY_JSON ') && changeAt==='after-status-write') stream='stream-two';
        return {ok:true};
      }
      if (url === '/api/firmware/upload') {
        posts++;
        if (nativeUpload) { nativeRequest=JSON.parse(options.body); nativeCommandsAtFlash=[...commandWrites]; return {ok:true,nvsReset:false}; }
        if (!benchUpload) throw Error('must not flash');
        benchRequest = JSON.parse(options.body);
        benchCommandsAtFlash = [...commandWrites];
        benchHasFlashed = true;
        return {ok:true, nvsReset:false};
      }
      throw Error('unexpected bridge call: '+url);
    }});
  vm.runInContext(source,ctx);
  const realValidateManifestForUpload=ctx.validateManifestForUpload;
  ctx.window = {addEventListener(){}};
  ctx.document = {querySelectorAll(){return [];}};
  nodes.firmwareGld4Model.options = [{value:'1',textContent:'Model 1'},{value:'2',textContent:'Model 2'},{value:'3',textContent:'Model 3'}];
  ctx.initFirmwareUploadDialog();
  assert.equal(nodes.firmwareGld4Model.options[0].textContent, 'Model 1 — LPG, Clean Air');
  assert.equal(nodes.firmwareGld4Model.options[1].textContent, 'Model 2 — LPG, Clean Air');
  assert.equal(nodes.firmwareGld4Model.options[2].textContent, 'Model 3 — LPG, Clean Air');
  // Real production gate: even an otherwise valid package is not fetched or
  // exposed for flashing before a reviewed release change.
  nodes.firmwareUploadModel.value='model_1_dataset_workflow_wifi';
  await ctx.loadBuiltinPackage('gld_atex');
  assert.equal(state.manifest,null);
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,true);
  assert.equal(packageGets,0);
  await ctx.performFirmwareUpload();
  assert.equal(posts,0);
  // Exercise the staged code in the isolated VM only; production stays gated.
  vm.runInContext('Object.values(ATEX_MODEL_SLOTS).forEach(slot => slot.available = true)',ctx);
  for (model=1; model<=3; model++) {
    nodes.firmwareUploadModel.value=`model_${model}_dataset_workflow_wifi`;
    await ctx.loadBuiltinPackage('gld_atex');
    const env=`gld_atex_model_${model}_dataset_workflow_wifi`;
    assert.equal(state.manifest.environment,env);
    assert.equal(ctx.hasNativeWorkflowSerial(state.manifest),true);
    assert.equal(ctx.isDatasetWifiEnvironment(env),true);
    assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
  }
  assert.equal(posts,0);
  packageValid=false;
  await ctx.loadBuiltinPackage('gld_atex');
  assert.equal(state.manifest,null);
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,true);
  assert.match(nodes.firmwareUploadPackage.textContent,/validator rejected/);
  await ctx.performFirmwareUpload();
  assert.equal(posts,0);
  packageValid=true; model=1;
  nodes.firmwareUploadModel.value='model_1_dataset_workflow_wifi';
  await ctx.loadBuiltinPackage('gld_atex');
  statusProfile='profile-1'; infoBoard='GLD ATEX MotherBoardGLDVer2';
  await ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1);
  assert.equal(commandWrites.at(-1),'LEASED_NONCE');
  infoBoard='stale old board';
  const beforeStale=commandWrites.length;
  await ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1);
  assert.equal(commandWrites.length,beforeStale+1,'ATEX proof must not depend on stale GET_INFO');
  infoBoard='GLD ATEX MotherBoardGLDVer2';
  nonceVersion='0.8.29';
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1), /versi firmware nonce ATEX/);
  nonceVersion='0.8.30'; wrongNonce=true;
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1), /nonce identity response timed out/);
  wrongNonce=false;
  for (const timing of ['before-challenge', 'after-status-write']) {
    stream='stream-one'; changeAt=timing; lastCommand=''; allStatusChecks=0;
    await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1), /Koneksi serial ATEX berubah/,
      `same COM must reject changed generation at ${timing}`);
  }
  stream=undefined; changeAt=''; lastCommand='';
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1), /Identitas koneksi serial ATEX tidak tersedia/);
  // Existing GLD1 readback does not acquire the new ATEX stream requirement.
  await ctx.verifyNativeWorkflowReadback({environment:'gld_model_1_dataset_workflow_wifi',firmwareVersion:'0.8.30'},'1001','COM999',1);
  stream='stream-one'; lastCommand='';
  nonceBoard='GLD2';
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1),/identitas board atau ID ATEX/);
  infoBoard='GLD2';
  vm.runInContext('validateManifestForUpload = () => ""', ctx);
  await ctx.performFirmwareUpload();
  assert.equal(posts,0,'legacy board identity must fail before flash');
  assert.match(nodes.firmwareUploadStatus.textContent,/identitas board ATEX belum terbukti/);
  infoBoard='GLD ATEX MotherBoardGLDVer2'; nonceBoard=infoBoard; statusProfile='other';
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1),/profil model/);
  state.activeSlot=2;
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'1001','COM999',1),/Slot GLD berubah/);
  assert.equal(ctx.hasNativeWorkflowSerial({environment:'gld_model_1_dataset_workflow_wifi',capabilities:{nativeSerial:true}}),true);
  assert.equal(posts,0); assert(packageGets>=5);
  state.activeSlot=1;
  // A fresh GLD1 board has no application that can answer GET_INFO. For an
  // ANY package the first device identity read must happen after the flash.
  nativeUpload=true;
  state.manifest={environment:'gld_model_1_dataset_workflow_wifi',firmwareVersion:'0.8.30',deviceId:'ANY',capabilities:{nativeSerial:true,datasetWifi:true}};
  nodes.firmwareUploadEnv.value='gld';
  nodes.firmwareResetNvs.checked=false;
  vm.runInContext('readPackageFiles = async () => ({})', ctx);
  const commandsBeforeNative = commandWrites.length;
  await ctx.performFirmwareUpload();
  assert.equal(nativeRequest.targetDeviceId, '', 'ANY package must not invent an ID');
  assert.equal(nativeCommandsAtFlash.length, commandsBeforeNative, 'no identity command before flashing');
  assert.equal(commandWrites.at(-1), 'GET_INFO', 'verify board only after flash');
  nativeUpload=false;
  posts=0;
  benchUpload=true;
  statusProfile='profile-1';
  nodes.firmwareUploadEnv.value='gld4';
  nodes.firmwareGld4Model.value='1';
  await ctx.loadBuiltinPackage('gld4');
  assert.equal(state.manifest.environment,benchEnv(1));
  assert.match(nodes.firmwareUploadPackage.textContent,/GLD4 · Model 1 — LPG, Clean Air \(kandidat uji\)/);
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
  assert.equal(nodes.firmwareResetNvs.disabled,true);
  assert.equal(nodes.firmwareResetNvs.checked,false);
  assert.equal(nodes.firmwareGld4ResetNvsHelp.hidden,false);
  assert.match(nodes.firmwareUploadPackage.textContent,/Paket hanya aplikasi.*bootloader dan tabel partisi/);
  pendingBootTimeout=true;
  const writesBeforeBenchFlash = commandWrites.length;
  await ctx.performFirmwareUpload();
  assert.equal(posts,1,'unidentified board on arbitrary COM reaches flash');
  assert.equal(benchRequest.env,benchEnv(1));
  assert.equal(benchRequest.resetNvs,false);
  assert.equal(benchRequest.benchConfirmed,true);
  assert.equal(benchRequest.expectedTelemetryStream,'stream-one');
  assert.equal(benchRequest.targetDeviceId,'');
  assert.equal(benchCommandsAtFlash.length, writesBeforeBenchFlash, 'no identity read or nonce before flash');
  assert.deepEqual(commandWrites.slice(writesBeforeBenchFlash, writesBeforeBenchFlash + 2), ['GET_INFO', 'LEASED_NONCE']);
  assert.equal(pendingBootTimeout,false);
  assert.equal(reconnectCount,1,'timeout requires a new serial stream before identity retry');
  assert.match(nodes.firmwareUploadStatus.textContent,/Firmware kandidat terverifikasi/);
  assert.equal(uploadDialogOpen, false, 'verified GLD4 upload closes its dialog');
  pendingBootTimeout=true;
  preserveStreamOnReconnect=true;
  const writesBeforeUnchangedStream = commandWrites.length;
  await assert.rejects(ctx.verifyNativeWorkflowReadback(state.manifest,'','COM999',1),
    /Sambungan baru untuk verifikasi GLD4 belum terkonfirmasi/);
  assert.deepEqual(commandWrites.slice(writesBeforeUnchangedStream), ['GET_INFO','LEASED_NONCE'], 'must not retry nonce on the same stream');
  preserveStreamOnReconnect=false;
  nodes.firmwareGld4Model.value='2';
  await ctx.performFirmwareUpload();
  assert.equal(posts,1,'changing models invalidates the previously loaded package');
  benchDeviceReadable=true;
  for (const model of [2, 3]) {
    nodes.firmwareGld4Model.value=String(model);
    statusProfile=`profile-${model}`;
    await ctx.loadBuiltinPackage('gld4');
    assert.equal(state.manifest.environment,benchEnv(model));
    assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
    await ctx.performFirmwareUpload();
    assert.equal(posts,model);
    assert.equal(benchRequest.env,benchEnv(model));
    assert.equal(benchRequest.resetNvs,false);
    assert.match(nodes.firmwareUploadStatus.textContent,/Firmware kandidat terverifikasi/);
  }
  assert.equal(recoveryPrompts,0,'uploads never request identity-based recovery');
  ctx.validateManifestForUpload=realValidateManifestForUpload;
  // GLD4 button remains usable even when admission cannot succeed. Missing
  // prerequisites must never fall back to a GLD1 upload or contact hardware.
  const previousPosts=posts, previousWrites=commandWrites.length;
  packageValid=false;
  await ctx.loadBuiltinPackage('gld4');
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
  await ctx.performFirmwareUpload();
  assert.match(nodes.firmwareUploadStatus.textContent,/Paket firmware GLD4 belum tersedia/);
  assert.equal(posts,previousPosts); assert.equal(commandWrites.length,previousWrites);
  packageValid=true;
  await ctx.loadBuiltinPackage('gld4');
  state.bridgeAvailable=false;
  await ctx.performFirmwareUpload();
  assert.match(nodes.firmwareUploadStatus.textContent,/bridge lokal belum terhubung/);
  assert.equal(posts,previousPosts); assert.equal(commandWrites.length,previousWrites);
  state.bridgeAvailable=true;
  nodes.firmwareUploadPort.value='';
  ctx.updateFirmwareResetGuard();
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
  await ctx.performFirmwareUpload();
  assert.match(nodes.firmwareUploadStatus.textContent,/Pilih port COM GLD4/);
  assert.equal(posts,previousPosts); assert.equal(commandWrites.length,previousWrites);
  nodes.firmwareUploadPort.value='COM999';
  state.manifestPackageFiles.delete('firmware.bin');
  assert.equal(state.manifestPackageFiles.has('firmware.bin'),false);
  await ctx.performFirmwareUpload();
  assert.match(nodes.firmwareUploadStatus.textContent,/Paket GLD4 tidak valid/);
  assert.equal(posts,previousPosts); assert.equal(commandWrites.length,previousWrites);
  await ctx.loadBuiltinPackage('gld4');
  // A second click while a serial lease is pending cannot launch a second
  // upload, but the user still receives a clear progress message.
  let releaseHold;
  ctx.holdGld4UploadSerial=()=>new Promise(resolve=>{releaseHold=resolve;});
  const pending=ctx.performFirmwareUpload();
  await Promise.resolve(); await Promise.resolve();
  assert.equal(nodes.firmwareUploadConfirmBtn.disabled,false);
  await ctx.performFirmwareUpload();
  assert.match(nodes.firmwareUploadStatus.textContent,/sedang berlangsung/);
  assert.equal(posts,previousPosts);
  releaseHold(()=>{});
  await pending;
  assert.equal(posts,previousPosts+1,'one click starts one upload');
  console.log('PASS ATEX release gate, same-COM stream pin and board/model readback; GLD1 native gate retained');
}
run().catch(err=>{console.error(err);process.exitCode=1;});
