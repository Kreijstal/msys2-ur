// Test the Node-API exports of the host executable without a system libnode.
#include <node_api.h>
#include <windows.h>

static napi_value answer(napi_env env, napi_callback_info info) {
  size_t argc = 1;
  napi_value input, output;
  int32_t value;
  if (napi_get_cb_info(env, info, &argc, &input, NULL, NULL) != napi_ok ||
      argc != 1 || napi_get_value_int32(env, input, &value) != napi_ok ||
      value != 21) {
    napi_throw_type_error(env, NULL, "expected 21");
    return NULL;
  }
  if (napi_create_int32(env, value * 2, &output) != napi_ok)
    return NULL;
  return output;
}

NAPI_MODULE_INIT() {
  (void)exports;
  uint32_t version;
  napi_value fn;
  if (napi_get_version(env, &version) != napi_ok || version < NAPI_VERSION ||
      !GetModuleHandleW(L"libv8-c160.dll") ||
      napi_create_function(env, "answer", NAPI_AUTO_LENGTH, answer, NULL, &fn) != napi_ok) {
    napi_throw_error(env, NULL, "missing Node-API or V8 c160");
    return NULL;
  }
  return fn;
}
