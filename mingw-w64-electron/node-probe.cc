// Exercise Electron's libnode and its V8 configuration in an embedding host.
#include <cstdio>
#include <string>
#include <vector>

#include "cppgc/platform.h"
#include "node.h"
#include "node_version.h"
#include "v8.h"

static_assert(NODE_MODULE_VERSION == 154);
static_assert(V8_MAJOR_VERSION == 16 && V8_EMBEDDER_DATA_ARRAY_SIZE == 40);

namespace {
int Run(node::MultiIsolatePlatform* platform,
        const node::InitializationResult& options) {
  std::vector<std::string> errors;
  auto setup = node::CommonEnvironmentSetup::Create(
      platform, &errors, options.args(), options.exec_args());
  for (const auto& error : errors)
    std::fprintf(stderr, "%s\n", error.c_str());
  if (!setup)
    return 1;

  auto* isolate = setup->isolate();
  v8::Locker locker(isolate);
  v8::Isolate::Scope entered(isolate);
  v8::HandleScope handles(isolate);
  v8::Context::Scope context(setup->context());
  auto* env = setup->env();
  const auto loaded = node::LoadEnvironment(env, R"js(
    const versions = process.versions;
    if (versions.node !== '26.15.0' || versions.modules !== '154' ||
        !versions.v8.startsWith('16.0.141.27-electron.27ffcd7390799f67'))
      throw Error(JSON.stringify(versions));
    const fs = require('fs');
    const path = require('path');
    const loaded = process.report.getReport().sharedObjects;
    const bin = process.env.C160_BIN;
    for (const dll of ['libv8-c160.dll', 'libv8_libbase-c160.dll']) {
      const match = loaded.filter(p => path.basename(p).toLowerCase() === dll);
      if (match.length !== 1 ||
          fs.realpathSync.native(match[0]).toLowerCase() !==
          fs.realpathSync.native(path.join(bin, dll)).toLowerCase())
        throw Error('Unexpected shared module ' + JSON.stringify(match));
      console.log('Loaded', match[0]);
    }
    const source = Buffer.from('0061736d01000000', 'hex');
    if (!WebAssembly.validate(source)) throw Error('WebAssembly failed');
    const load = require('module').createRequire(process.execPath);
    const answer = load('./probe.node');
    if (answer(21) !== 42) throw Error('Node-API callback failed');
    require('assert').throws(() => answer('21'), TypeError);
    console.log('PASS Node-API addon and exception propagation');
    process.exitCode = 1;
    setImmediate(() => {
      if (require('vm').runInNewContext('6 * 7') !== 42)
        throw Error('V8 context failed');
      console.log('PASS Electron libnode', versions.node, 'ABI', versions.modules,
                  'V8', versions.v8, 'WebAssembly, context and event loop');
      process.exitCode = 0;
    });
  )js");
  const int status = loaded.IsEmpty() ? 1 : node::SpinEventLoop(env).FromMaybe(1);
  node::Stop(env);
  return status;
}
}  // namespace

int main(int argc, char** argv) {
  if (argc != 1)
    return 2;
  auto options = node::InitializeOncePerProcess(
      {argv[0]}, {node::ProcessInitializationFlags::kNoInitializeV8,
                  node::ProcessInitializationFlags::kNoInitializeNodeV8Platform,
                  node::ProcessInitializationFlags::kNoInitializeCppgc,
                  node::ProcessInitializationFlags::kDisableNodeOptionsEnv});
  for (const auto& error : options->errors())
    std::fprintf(stderr, "%s\n", error.c_str());
  if (options->early_return())
    return 1;
  auto platform = node::MultiIsolatePlatform::Create(2);
  v8::V8::InitializePlatform(platform.get());
  cppgc::InitializeProcess(platform->GetPageAllocator());
  v8::V8::Initialize();
  const int status = Run(platform.get(), *options);
  v8::V8::Dispose();
  cppgc::ShutdownProcess();
  v8::V8::DisposePlatform();
  node::TearDownOncePerProcess();
  return status;
}
