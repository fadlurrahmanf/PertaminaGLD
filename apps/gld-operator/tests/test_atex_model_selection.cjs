const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const source = fs.readFileSync(path.join(__dirname, "../js/firmware.js"), "utf8");
const constants = source.slice(source.indexOf("const GLD_MODEL_SLOTS ="), source.indexOf("let builtinPackageRequestId"));
const functions = source.slice(source.indexOf("function selectedGld4Firmware("), source.indexOf("\nasync function refreshFirmwareUploadPorts("));
const fields = {
  firmwareUploadEnv: { value: "gld" },
  firmwareUploadModel: { value: "model_1_dataset_workflow_wifi", disabled: false },
  firmwareUploadModelStatus: { textContent: "" },
  firmwareGld4ModelWrap: { hidden: true },
  firmwareUploadModelWrap: { hidden: false },
  firmwareGld4Model: { value: "1" },
};
const { select, selectedGld4Firmware } = new Function("$", `${constants}\n${functions}\nreturn {select: updateModelSelection, selectedGld4Firmware};`)((id) => fields[id]);
for (const model of [1, 2, 3]) {
  fields.firmwareUploadModel.value = `model_${model}_dataset_workflow_wifi`;
  fields.firmwareUploadEnv.value = "gld";
  assert.equal(select().environment, `gld_model_${model}_dataset_workflow_wifi`);
  assert.equal(select().available, true);
  fields.firmwareUploadEnv.value = "gld_atex";
  const atex = select();
  assert.equal(atex.environment, `gld_atex_model_${model}_dataset_workflow_wifi`);
  assert.equal(atex.available, false);
  assert.match(atex.detail, /Rilis Dataset Wi-Fi ATEX belum dibuka/);
  assert.match(atex.detail, /board GLD4/);
  assert.equal(fields.firmwareUploadModel.disabled, false);
  assert.match(fields.firmwareUploadModelStatus.textContent, /GLD ATEX/);
}
fields.firmwareUploadEnv.value = "gld";
fields.firmwareUploadModel.value = "model_1_h2_dataset_workflow_wifi";
assert.equal(select().environment, "gld_model_1_h2_dataset_workflow_wifi");
assert.equal(select().label, "Model 1 (H2, LPG, Clean Air)");
assert.match(fields.firmwareUploadModelStatus.textContent, /validasi gas pada board belum dilakukan/);
fields.firmwareUploadEnv.value = "gld_atex";
assert.equal(select().available, false);
fields.firmwareUploadEnv.value = "gld_v2";
assert.equal(select(), null);
assert.equal(fields.firmwareUploadModel.disabled, true);
fields.firmwareUploadEnv.value = "gld4";
assert.equal(select(), null);
assert.equal(fields.firmwareGld4ModelWrap.hidden, false);
assert.equal(fields.firmwareUploadModelWrap.hidden, true);
for (const model of [1, 2, 3]) {
  fields.firmwareGld4Model.value = String(model);
  assert.equal(selectedGld4Firmware().environment, `gld_atex_model_${model}_running_dataset_candidate`);
  assert.equal(selectedGld4Firmware().label, `Model ${model}`);
}
fields.firmwareGld4Model.value = "4";
assert.equal(selectedGld4Firmware(), undefined);
console.log("GLD1 model selection and fail-closed ATEX slots: PASS");
