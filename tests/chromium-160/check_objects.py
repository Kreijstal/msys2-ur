"""Compile individual sources or whole jumbo units with the product's GN rules."""

import argparse
import os
import re
import shlex
import subprocess
from pathlib import Path

from compare_sources import SOURCE

COMMON = {
    "cc/paint/paint": ("paint_op_buffer",),
    "components/autofill/core/browser/country_data": ("country_data",),
    "components/autofill/core/browser/country_native_names_generator": (
        "generate_country_native_names",
    ),
    "components/discardable_memory/service/service": (
        "discardable_shared_memory_manager",
    ),
    "gpu/command_buffer/service/gles2_sources": ("d3d_image_backing",),
    "media/ffmpeg/ffmpeg": ("ffmpeg_common",),
    "media/filters/filters": ("ffmpeg_audio_decoder", "ffmpeg_demuxer", "ffmpeg_glue"),
    "services/webnn/public/cpp/win": ("platform_functions_win",),
    "third_party/dawn/src/dawn/native/sources": ("ProcTable", "Device", "Surface"),
    "third_party/blink/renderer/core/core": ("miscellaneous_operations",),
    "third_party/blink/renderer/platform/character_data_generator": (
        "character_property_data_generator",
    ),
    "third_party/blink/renderer/platform/wtf/wtf": ("string_impl",),
    "third_party/pdfium/core/fxcodec/fxcodec": ("icc_transform",),
    "third_party/pdfium/core/fpdfapi/page/page": (
        "cpdf_colorspace", "cpdf_dib", "cpdf_docpagedata", "cpdf_iccprofile",
    ),
    "ui/gl/gl": ("direct_composition_support",),
}
FRONTENDS = {
    "chromium": "chrome/chrome_initial",
    "electron": "electron/electron_lib",
    "qt": "qtcore/QtWebEngineCore",
}

JUMBO_GROUPS = (
    "content/browser/browser",
    "extensions/browser/browser_sources",
    "net/net",
    "services/network/network_service",
    "third_party/blink/renderer/core/core",
    "third_party/blink/renderer/platform/platform",
)

JUMBO_REGRESSIONS = (
    "content/browser/compositor/viz_process_transport_factory.cc",
    "content/browser/devtools/devtools_frontend_host_impl.cc",
    "content/browser/devtools/web_contents_devtools_agent_host.cc",
    "content/browser/installedapp/installed_app_provider_impl.cc",
    "content/browser/loader/keep_alive_url_loader.cc",
    "content/browser/loader/keep_alive_url_loader_service.cc",
    "content/browser/loader/navigation_url_loader_impl.cc",
    "content/browser/loader/url_loader_factory_utils.cc",
    "content/browser/loader/url_loader_throttles.cc",
    "content/browser/log_console_message.cc",
    "content/browser/renderer_host/render_widget_host_view_event_handler.cc",
    "content/browser/renderer_host/unbounded_surface_window_aura.cc",
    "content/browser/webid/delegation/email_verifier_network_request_manager.cc",
    "third_party/blink/renderer/core/css/css_primitive_value.cc",
    "third_party/blink/renderer/core/editing/visible_units.cc",
)

ELECTRON_LIB_STARTUP = (
    "command_line_args",
    "electron_command_line",
    "fuses",
    "electron_content_client",
    "electron_main_delegate",
    "electron_bindings",
    "javascript_environment",
    "node_bindings",
    "node_bindings_win",
    "node_main",
    "node_service",
)
ELECTRON_STARTUP = ("electron_main_win", *ELECTRON_LIB_STARTUP)

CHROMIUM_DLLS = {
    "chrome_dll": "ChromeMain",
    "chrome_renderer": "ChromeRendererMain",
}
CONTENT_CLIENT = ("chrome_content_client", "chrome_content_client_constants")

WEBNN_DAWN = {
    "services/webnn/webnn_service": ("graph_impl_litert",),
    "third_party/litert/litert_runtime_accelerators": ("gpu_registry",),
    "third_party/litert/ml_drift_webgpu_accelerator": (
        "ml_drift_delegate_create", "ml_drift_webgpu_accelerator",
    ),
    "third_party/litert/ml_drift_delegate": ("delegate_webgpu", "gpu_backend_webgpu"),
    "third_party/ml_drift/ml_drift": ("instance", "environment"),
    "third_party/dawn/src/dawn/proc_static": ("dawn_proc",),
    "third_party/dawn/src/dawn/native/static": (
        "DawnNative", "OpenGLBackend", "VulkanBackend",
    ),
    "third_party/dawn/src/dawn/native/sources": ("BackendGL", "BackendVk", "ProcTable"),
}
WEBNN_OBJECTS = {
    name: f"obj/{group}/{name}.o"
    for group, names in WEBNN_DAWN.items()
    for name in names
}

PRODUCTS = {
    "chromium": {
        **COMMON,
        "chrome/browser/ui/browser_commands_impl": ("browser_commands",),
        "chrome/browser/ui/tabs/tab_strip_impl": ("tab_strip_model",),
        "chrome/browser/ui/tabs/saved_tab_groups/impl": (
            "local_tab_group_listener",
            "tab_group_sync_delegate_desktop",
        ),
        "chrome/browser/ui/views/tabs/tab_strip_impl": (
            "browser_tab_strip_controller",
        ),
        "chrome/browser/ui/views/tabs/common/impl": (
            "tab_strip_collection_controller",
        ),
        "chrome/chrome_initial": ("chrome_exe_main_win", "main_dll_loader_win"),
        "chrome/common/common_lib": CONTENT_CLIENT,
    },
    "electron": {
        **COMMON,
        "chrome/browser/picture_in_picture/impl": (
            "picture_in_picture_window_manager",
        ),
        "chrome/browser/ui/views/overlay/impl": ("video_overlay_window_views",),
        "electron/electron_app": ("electron_main_win",),
        "electron/electron_lib": (
            *ELECTRON_LIB_STARTUP,
            "electron_api_msix_updater",
            "certificate_viewer_win",
            "electron_api_menu_views",
            "accessibility_ui",
            "native_window_views_win",
        ),
    },
    "qt": {
        **COMMON,
        "content/common/common": ("font_list_win",),
        "gpu/vulkan/init/init": ("vulkan_factory",),
        "ui/base/base": ("os_exchange_data_provider_factory",),
        "components/favicon/core/core": ("favicon_handler",),
        "components/favicon/core/history_implementation": ("favicon_service_impl",),
        "ui/base/clipboard/clipboard": ("clipboard_win",),
        "cc/cc": ("render_frame_metadata", "layer_tree_host_impl"),
        "cc/mojom/shared_mojom_traits": ("render_frame_metadata_mojom_traits",),
        "extensions/common/common": ("url_pattern",),
        "components/user_prefs/user_prefs": ("user_prefs",),
        "content/public/browser/browser_sources": ("web_contents_delegate", "ax_inspect_factory"),
        "ui/accessibility/platform/platform": (
            "ax_api_type",
            "ax_platform_node",
            "browser_accessibility",
            "browser_accessibility_manager",
        ),
        "qtcore/qtwebengine_spellcheck_sources": (
            "spell_check_host_chrome_impl",
            "spell_check_initialization_host_impl",
            "spellcheck_custom_dictionary",
            "spellcheck_factory",
            "spellcheck_hunspell_dictionary",
            "spellcheck_service",
            "spelling_request",
        ),
        "chrome/browser/profiles/profile": (
            "profile",
            "profile_selections",
            "profile_keyed_service_factory",
            "refcounted_profile_keyed_service_factory",
        ),
        "qtcore/qtwebengine_sources": (
            "accessibility_ui",
            "printer_query",
            "print_job",
            "print_job_manager",
            "print_job_worker",
        ),
        "qtcore/QtWebEngineCore": (
            "chromium_overrides",
            "browser_main_parts_qt",
            "web_engine_context",
            "web_contents_view_qt",
            "plugin_info_host_qt",
            "plugin_service_filter_qt",
            "browser_accessibility_qt",
            "browser_accessibility_manager_qt",
            "accessibility_activation_observer",
            "accessibility_tree_formatter_qt",
            "client_hints",
            "extension_host_delegate_qt",
            "certificate_error_controller",
            "resource_bundle_qt",
            "find_text_helper",
            "file_system_access_permission_grant_qt",
            "media_capture_devices_dispatcher",
            "proxy_config_service_qt",
            "touch_handle_drawable_qt",
            "cookie_monster_delegate_qt",
            "proxying_restricted_cookie_manager_qt",
            "render_configuration",
            "render_frame_observer_qt",
            "web_channel_ipc_transport",
            "web_channel_ipc_transport_host",
            "web_engine_page_render_frame",
            "content_settings_observer_qt",
            "web_engine_page_host",
            "user_resource_controller",
            "user_resource_controller_host",
            "content_renderer_client_qt",
            "content_settings_manager_qt",
            "delegated_frame_host_client_qt",
            "render_widget_host_view_qt",
            "profile_io_data_qt",
            "profile_qt",
            "ssl_host_state_delegate_qt",
            "file_system_access_permission_context_qt",
            "permission_manager_qt",
            "extension_system_qt",
            "pdf_document_helper_client_qt",
            "print_view_manager_base_qt",
            "print_view_manager_qt",
            "print_web_view_helper_delegate_qt",
            "content_browser_client_qt",
            "color_chooser_qt",
            "touch_selection_controller_client_qt",
            "touch_selection_menu_controller",
            "content_client_qt",
            "content_main_delegate_qt",
            "display_overrides",
            "display_software_output_surface",
            "native_skia_output_device",
            "native_skia_output_device_opengl",
            "native_skia_output_device_direct3d11",
            "native_skia_output_device_vulkan",
            "vulkan_implementation_qt",
            "devtools_frontend_qt",
            "web_contents_adapter_client",
            "web_contents_delegate_qt",
            "webui_controller_factory_qt",
            "version_ui_qt",
            "extensions_api_provider_qt",
            "extension_loader",
            "extension_manager",
            "extensions_client_qt",
            "extension_system_factory_qt",
            "unpacked_extension_installer",
            "management_api_delegate_qt",
            "extensions_browser_client_qt",
            "component_extension_resource_manager_qt",
            "extensions_api_client_qt",
            "extensions_renderer_api_provider_qt",
            "loadable_plugin_placeholder_qt",
            "pdf_iframe_navigation_throttle_qt",
            "pdf_stream_delegate_qt",
            "visited_links_manager_qt",
            "favicon_service_factory_qt",
            "protocol_handler_registry_factory",
            "protocol_handler_registry_delegate_qt",
            "resource_request_body_qt",
            "plugin_response_interceptor_url_loader_throttle",
            "custom_url_loader_factory",
            "system_network_context_manager",
            "web_engine_settings",
            "proxying_url_loader_factory_qt",
            "profile_adapter",
            "favicon_driver_qt",
            "autofill_client_qt",
            "autofill_popup_controller",
            "web_contents_adapter",
        ),
    },
}


QT_JUMBO = {
    "services/network/network_service": ("network_context", "cookie_manager"),
    "content/browser/browser": (
        "storage_partition_impl",
        "http_error_navigation_throttle",
        "web_contents_impl",
        "web_contents_view_aura",
    ),
    "third_party/blink/renderer/core/core": (
        "color_chooser_ui_controller",
        "chrome_client_impl",
    ),
    "third_party/blink/renderer/platform/platform": (
        "render_frame_metadata_observer_impl",
    ),
}


QT_FACTORIES = (
    "chromium_overrides",
    "web_contents_view_aura",
    "font_list_win",
    "os_exchange_data_provider_factory",
    "vulkan_factory",
)


# Keep the two features.cc inputs distinct in private-check as well as GN.
QT_SERVICES = {
    name: f"obj/qtcore/qtwebengine_sources/{name}.o"
    for name in (
        "chrome_signin_client",
        "chrome_signin_client_factory",
        "force_signin_verifier",
        "identity_manager_factory",
        "profile_metrics_service_factory",
        "wait_for_network_callback_helper_chrome",
        "webrtc_event_log_manager",
        "webrtc_event_log_manager_common",
        "webrtc_event_log_uploader",
        "webrtc_log_uploader",
        "webrtc_logging_controller",
        "webrtc_text_log_handler",
    )
}
QT_SERVICES.update(
    pref_service_adapter="obj/qtcore/QtWebEngineCore/pref_service_adapter.o",
    browser_actuator_features="obj/components/browser_actuator/public/feature_list/features.o",
    site_token_features="obj/qtcore/qtwebengine_sources/features.o",
)

QT_DEVTOOLS = {
    name: f"obj/qtcore/devtools_sources/{name}.o"
    for name in (
        "devtools_dispatch_http_request_params",
        "devtools_embedder_message_dispatcher",
        "devtools_eye_dropper",
        "devtools_file_helper",
        "devtools_file_storage",
        "devtools_file_system_indexer",
        "devtools_file_watcher",
        "devtools_http_service_handler",
        "devtools_http_service_registry",
        "devtools_settings",
        "devtools_ui_bindings",
        "gdp_service_handler",
        "url_constants",
        "visual_logging",
    )
}
QT_DEVTOOLS.update(
    devtools_features="obj/qtcore/devtools_sources/features.o",
    devtools_ui="obj/qtcore/qtwebengine_sources/devtools_ui.o",
    devtools_ui_data_source="obj/qtcore/qtwebengine_sources/devtools_ui_data_source.o",
    devtools_frontend_qt="obj/qtcore/QtWebEngineCore/devtools_frontend_qt.o",
    webui_controller_factory_qt="obj/qtcore/QtWebEngineCore/webui_controller_factory_qt.o",
)

QT_PRINTING = (
    "printer_query",
    "print_job",
    "print_job_manager",
    "print_job_worker",
    "print_view_manager_base_qt",
    "print_view_manager_qt",
    "print_web_view_helper_delegate_qt",
)


QT_SPELLCHECK = PRODUCTS["qt"]["qtcore/qtwebengine_spellcheck_sources"]

QT_CAPTURE = {
    name: f"obj/qtcore/{group}/{name}.o"
    for group, names in {
        "QtWebEngineCore": ("desktop_media_controller", "media_capture_devices_dispatcher"),
        "qtwebengine_sources": (
            "native_desktop_media_list",
            "webrtc_text_log_handler",
            "window_capture_win",
        ),
    }.items()
    for name in names
}

QT_ACCESSIBILITY = (
    "ax_inspect_factory",
    "ax_api_type",
    "ax_platform_node",
    "browser_accessibility",
    "browser_accessibility_manager",
    "accessibility_activation_observer",
    "accessibility_tree_formatter_qt",
    "browser_accessibility_qt",
    "browser_accessibility_manager_qt",
    "accessibility_ui",
    "profile",
    "spellcheck_service",
)


QT_PUSH = {
    name: f"obj/{group}/{name}.o"
    for group, names in {
        "qtcore/QtWebEngineCore": (
            "profile_qt",
            "profile_adapter",
            "pref_service_adapter",
            "permission_manager_qt",
            "platform_notification_service_qt",
        ),
        "qtcore/qtwebengine_sources": (
            "gcm_product_util",
            "gcm_profile_service_factory",
            "instance_id_profile_service_factory",
            "push_messaging_app_identifier",
            "push_messaging_notification_manager",
            "push_messaging_refresher",
            "push_messaging_service_factory",
            "push_messaging_service_impl",
            "push_messaging_unsubscribed_entry",
        ),
        "chrome/browser/profiles/profile": (
            "profile",
            "profile_selections",
            "profile_keyed_service_factory",
        ),
        "components/gcm_driver/gcm_driver": ("gcm_profile_service",),
        "components/gcm_driver/instance_id/instance_id": ("instance_id_profile_service",),
        "components/os_crypt/async/browser/browser": ("os_crypt_async", "os_crypt_win"),
        "components/os_crypt/async/browser/dpapi_key_provider": ("dpapi_key_provider",),
    }.items()
    for name in names
}


# Keep distinct names for the two generated registries and schema bundles.
QT_EXTENSIONS = {
    "extensions_browser_client_qt": "obj/qtcore/QtWebEngineCore/extensions_browser_client_qt.o",
    "spellcheck_service": "obj/qtcore/qtwebengine_spellcheck_sources/spellcheck_service.o",
}
for owner, types in (
    ("chrome", ("enterprise_hardware_platform", "webrtc_logging_private")),
    ("qtwebengine", ("resources_private", "tabs", "webrtc_desktop_capture_private")),
):
    browser = f"obj/{owner}/browser/extensions/api"
    common = f"obj/{owner}/common/extensions/api"
    QT_EXTENSIONS[f"{owner}_registry"] = (
        f"{browser}/api_registration/generated_api_registration.o"
    )
    QT_EXTENSIONS[f"{owner}_schemas"] = (
        f"{common}/generated_api_json_strings/generated_schemas.o"
    )
    for api in types:
        QT_EXTENSIONS[api] = f"{common}/generated_api_types/{api}.o"
        impl = (
            "obj/qtcore/qtwebengine_sources"
            if owner == "chrome"
            else f"{browser}/{api}"
        )
        QT_EXTENSIONS[f"{api}_api"] = f"{impl}/{api}_api.o"


QT_HANDLERS = {
    "chrome": {
        "EnterpriseHardwarePlatformGetHardwarePlatformInfoFunction",
        "WebrtcLoggingPrivateSetMetaDataFunction",
        "WebrtcLoggingPrivateStartFunction",
        "WebrtcLoggingPrivateSetUploadOnRenderCloseFunction",
        "WebrtcLoggingPrivateStopFunction",
        "WebrtcLoggingPrivateStoreFunction",
        "WebrtcLoggingPrivateUploadFunction",
        "WebrtcLoggingPrivateDiscardFunction",
        "WebrtcLoggingPrivateStartRtpDumpFunction",
        "WebrtcLoggingPrivateStopRtpDumpFunction",
        "WebrtcLoggingPrivateStartAudioDebugRecordingsFunction",
        "WebrtcLoggingPrivateStopAudioDebugRecordingsFunction",
        "WebrtcLoggingPrivateStartEventLoggingFunction",
        "WebrtcLoggingPrivateGetLogsDirectoryFunction",
    },
    "qtwebengine": {
        "ResourcesPrivateGetStringsFunction",
        "TabsUpdateFunction",
        "WebrtcDesktopCapturePrivateChooseDesktopMediaFunction",
    },
}


def check_qt_registries(out):
    """Only enable the extension functions supplied by this embedder."""
    for owner, expected in QT_HANDLERS.items():
        path = out / f"gen/{owner}/browser/extensions/api/generated_api_registration.cc"
        handlers = re.findall(
            r"&NewExtensionFunction<(\w+)>", path.read_text(encoding="utf-8")
        )
        if sorted(handlers) != sorted(expected):
            raise ValueError(f"Unexpected {owner} extension registry in {path}")


def check_qt_extensions(symbols):
    """Require both providers, both generated registries and every handler."""
    for root, owner in (("chrome", "Chrome"), ("qtwebengine", "QtWebEngine")):
        for symbol in (
            f"{owner}ExtensionsBrowserAPIProvider::RegisterExtensionFunctions(",
            f"api::{owner}GeneratedFunctionRegistry::RegisterAll(",
            f"api::{owner}GeneratedSchemas::Get(",
            *(f"{name}::Run()" for name in QT_HANDLERS[root]),
        ):
            if f" T extensions::{symbol}" not in symbols:
                raise ValueError(f"Missing Qt extension definition for {symbol}")
    for symbol in (
        "search::kIsNTPProcessKey",
        "features::kInitialWebUI",
        "extensions::ExtensionTabUtil::",
        "WebRtcLoggingController::UploadLog(",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt requires Chrome desktop symbol {symbol}")


def check_qt_push(symbols):
    """Keep delivery and permission handling inside the receiving Qt profile."""
    for symbol in (
        "QtWebEngineCore::ProfileQt::GetPushMessagingService(",
        "QtWebEngineCore::ProfileAdapter::setPushServiceEnabled(",
        "QtWebEngineCore::PermissionManagerQt::ResetPermission(",
        "QtWebEngineCore::PlatformNotificationServiceQt::ReadNextPersistentNotificationId(",
        "PushMessagingServiceFactory::NotificationPermissionChanged(",
        "PushMessagingServiceFactory::ResetForProfile(",
        "PushMessagingServiceImpl::OnMessage(",
        "PushMessagingServiceImpl::DeliverNextQueuedMessageForServiceWorkerRegistration(",
        "PushMessagingServiceImpl::Shutdown(",
        "PushMessagingNotificationManager::ProcessSilentPush(",
        "gcm::GCMProfileServiceFactory::GetForProfile(",
        "instance_id::InstanceIDProfileServiceFactory::GetForProfile(",
        "os_crypt_async::DPAPIKeyProvider::GetKey(",
        "os_crypt_async::OSCryptAsync::GetInstance(",
        "os_crypt_async::InitWithExistingKey(",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt push definition for {symbol}")
    for symbol in (
        "BudgetDatabase::",
        "ForEachCurrentBrowserWindow",
        "PlatformNotificationServiceFactory::",
        "HostContentSettingsMapFactory::",
        "PermissionRevocationRequest::",
        "g_browser_process",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt push requires Chrome desktop symbol {symbol}")


def check_qt_capture(symbols):
    """Resolve the window checks and WebRTC diagnostics in the Qt embedder."""
    for symbol in (
        "QtWebEngineCore::DesktopMediaControllerPrivate::selectWindow(",
        "QtWebEngineCore::MediaCaptureDevicesDispatcher::handleMediaAccessPermissionResponse(",
        "QtWebEngineCore::MediaCaptureDevicesDispatcher::processDesktopCaptureAccessRequest(",
        "NativeDesktopMediaList::Refresh(",
        "WebRtcTextLogHandler::StartLogging(",
        "IsWindowSharingBlockedByDataProtection(content::DesktopMediaID const&)",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt capture definition for {symbol}")
    for symbol in ("__imp_GetWindowDisplayAffinity", "kAudioServiceSandbox"):
        if f" U {symbol}" not in symbols:
            raise ValueError(f"Missing Qt capture dependency {symbol}")
    for symbol in ("IsAudioServiceSandboxEnabled(", "g_browser_process"):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt capture requires Chrome desktop symbol {symbol}")


def check_qt_spellcheck(symbols):
    """The Windows host instantiates SpellingRequest for local text checks."""
    for symbol in (
        "SpellCheckHostChromeImpl::RequestTextCheck(",
        "SpellCheckHostChromeImpl::InitializeDictionaries(",
        "SpellcheckService::GetDictionaries(",
        "SpellingRequest::SpellingRequest(PlatformSpellChecker*",
        "SpellingRequest::CombineResults(",
        "SpellingRequest::~SpellingRequest(",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt spellcheck definition for {symbol}")
    if " U SpellingRequest::" in symbols:
        raise ValueError("Unresolved Qt spelling request")


def check_qt_accessibility(symbols):
    """Keep the Chromium entry points, Qt providers and both manager overloads."""
    for symbol in (
        "content::AXInspectFactory::CreateBlinkFormatter(",
        "content::AXInspectFactory::CreatePlatformFormatter(",
        "content::AXInspectFactory::CreateFormatter(",
        "content::AXInspectFactory::CreateRecorder(",
        "content::AXInspectFactory::SupportedApis(",
        "content::AXInspectFactory::DefaultPlatformFormatterType(",
        "content::AXInspectFactory::DefaultPlatformRecorderType(",
        "ui::BrowserAccessibility::Create(",
        "ui::BrowserAccessibilityManager::Create(ui::AXTreeUpdate const&",
        "ui::BrowserAccessibilityManager::Create(ui::AXNodeIdDelegate&",
        "ui::BrowserAccessibilityManagerQt::BrowserAccessibilityManagerQt(",
        "QtWebEngineCore::BrowserAccessibilityQt::BrowserAccessibilityQt(",
        "AccessibilityUIMessageHandler::HandleRequestWebContentsTree(",
        "Profile::IsRegularProfile(",
        "SpellcheckService::SpellcheckService(",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt accessibility definition for {symbol}")
    for symbol in (
        "ForEachCurrentBrowserWindowInterfaceOrderedByActivation(",
        "WindowMetadataController::",
        "profiles::IsRegularUserProfile(",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt requires Chrome desktop symbol {symbol}")


def check_qt_devtools(symbols):
    """Keep the bundled inspector and Qt delegate independent of Chrome UI."""
    for symbol in (
        "QtWebEngineCore::DevToolsFrontendQt::Show(",
        "QtWebEngineCore::DevToolsFrontendQt::OpenInNewTab(",
        "QtWebEngineCore::WebUIControllerFactoryQt::CreateWebUIControllerForURL(",
        "DevToolsUI::GetTrustPolicy(",
        "DevToolsDataSource::StartDataRequest(",
        "DevToolsUIBindings::IsValidFrontendURL(",
        "DevToolsUIBindings::ReadyToCommitNavigation(",
        "DevToolsUIBindings::DispatchHttpRequest(",
        "DevToolsUIBindings::GetHostConfigDictionary(",
        "DevToolsUIBindings::SaveToFile(",
        "ImpressionEvent::ImpressionEvent(",
        "ImpressionEvent::~ImpressionEvent(",
        "DevToolsFileHelper::ConnectAutomaticFileSystem(",
        "DevToolsHttpServiceRegistry::Request(",
        "DevToolsHttpServiceRegistry::RequestAsStream(",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt DevTools definition for {symbol}")
    for symbol in (
        "g_browser_process",
        "AidaClient::",
        "AidaServiceHandler::",
        "GcaServiceHandler::",
        "GlobalBrowserCollection::",
        "DevToolsInfoBarDelegate::",
        "DevToolsSelectFileDialog::",
        "DevToolsTargetsUIHandler::",
        "DownloadPrefs::",
        "FileSystemAccessPermissionContextFactory::",
        "HatsServiceFactory::",
        "IsInspectionAllowed(",
        "SyncServiceFactory::",
        "TemplateURLServiceFactory::",
        "ThemeServiceFactory::",
        "ThemeSource::",
        "UserEducationServiceFactory::",
        "about_flags::",
        "chrome::AttemptRestart(",
        "chrome::ShowTabModal(",
        "extensions::ExtensionManagementFactory::",
        "flags_ui::",
        "platform_util::",
        "search::GetNewTabPageURL(",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt DevTools requires Chrome desktop symbol {symbol}")


def check_qt_printing(symbols):
    """The Qt frontend supplies a complete document and its own print locale."""
    for symbol in (
        "QtWebEngineCore::PrintViewManagerBaseQt::CreateNewPrintJob(",
        "QtWebEngineCore::PrintViewManagerQt::PrintToPDFInternal(",
        "printing::PrintJob::Initialize(",
        "printing::PrintJobManager::OnStarted(",
        "printing::PrintJobWorker::SpoolDocument(",
        "printing::PrinterQuery::Create(",
        "printing::getApplicationLocale",
    ):
        if f" T {symbol}" not in symbols:
            raise ValueError(f"Missing Qt printing definition for {symbol}")
    for symbol in (
        "g_browser_process",
        "prefs::kPdfUseSkiaRendererEnabled",
        "printing::PdfConverter::",
        "printing::PrinterQueryOop::",
        "printing::ShouldPrintJobOop(",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt printing requires Chrome desktop symbol {symbol}")


def check_qt_services(symbols):
    """Check the selected service providers in the relocatable Qt link."""
    for symbol in (
        "ChromeSigninClient::ChromeSigninClient(",
        "IdentityManagerFactory::GetForProfile(",
        "ProfileMetricsServiceFactory::GetForProfile(",
        "WaitForNetworkCallbackHelperChrome::WaitForNetworkCallbackHelperChrome(",
        "browser_actuator::kBrowserActuatorOAuth2ScopeParam",
        "site_token_provider::features::kSiteTokenOAuth2Scope",
        "webrtc_event_logging::DoesProfileDefaultToLoggingEnabled(",
        "webrtc_event_logging::WebRtcEventLogUploaderImpl::StartUpload(",
        "WebRtcLogUploader::GetInstance(",
        "WebRtcLoggingController::IsWebRtcTextLogAllowed(",
        "WebRtcTextLogHandler::StartLogging(",
    ):
        if not re.search(r" [TRD] " + re.escape(symbol), symbols):
            raise ValueError(f"Missing Qt service definition for {symbol}")
    for symbol in (
        "g_browser_process",
        "BookmarkModelFactory::",
        "CookieSettingsFactory::",
        "HostContentSettingsMapFactory::",
        "UnexportableKeyServiceFactory::",
        "WebDataServiceFactory::",
        "ProfileManager::",
        "ProfilePicker::",
        "signin_util::ReauthWithCredentialProviderIfPossible(",
    ):
        if f" U {symbol}" in symbols:
            raise ValueError(f"Qt service requires Chrome desktop symbol {symbol}")


def check_chromium_startup(symbols, entry):
    """Follow each DLL's own delegate through the call to Chromium content."""
    for symbol in (
        f"T {entry}",
        "T DllMain",
        "T ChromeMainDelegate::BasicStartupComplete()",
        "T ChromeMainDelegate::CreateContentClient()",
        "T ChromeContentClient::ChromeContentClient()",
        "R ChromeContentClient::kPDFInternalPluginPath",
        "U content::ContentMain(content::ContentMainParams)",
    ):
        if not re.search(rf" {re.escape(symbol)}$", symbols, re.MULTILINE):
            raise ValueError(f"{entry} missing {symbol}")
    if re.search(r" U Chrome(ContentClient|MainDelegate)::", symbols):
        raise ValueError(f"{entry} has unresolved client or delegate references")


def check_electron_startup(symbols):
    """Resolve both paths from wWinMain up to the Chromium and Node libraries."""
    if not re.search(r" T wWinMain$", symbols, re.MULTILINE):
        raise ValueError("Missing Electron entry point wWinMain")
    for symbol in (
        "electron::CheckCommandLineArguments(",
        "electron::ElectronCommandLine::Init(",
        "electron::fuses::IsRunAsNodeEnabled()",
        "electron::ElectronContentClient::ElectronContentClient(",
        "electron::ElectronMainDelegate::BasicStartupComplete()",
        "electron::ElectronBindings::BindProcess(",
        "electron::JavascriptEnvironment::JavascriptEnvironment(",
        "electron::NodeBindings::Create(",
        "electron::NodeBindings::CreateEnvironment(",
        "electron::NodeBindingsWin::PollEvents()",
        "electron::NodeMain()",
        "electron::NodeService::Initialize(",
    ):
        if f" T {symbol}" not in symbols or f" U {symbol}" in symbols:
            raise ValueError(f"Missing or unresolved Electron startup symbol {symbol}")
    for symbol in (
        "content::ContentMain(",
        "node::InitializeOncePerProcess(",
        "node::LoadEnvironment(",
        "node::SpinEventLoop(",
        "node::TearDownOncePerProcess()",
    ):
        if f" U {symbol}" not in symbols:
            raise ValueError(f"Missing external Electron startup reference {symbol}")


def check_webnn_graph(symbols):
    # Looking at the merged object alone would miss a disconnected call site.
    for name in ("LiteRtAcceleratorImpl", "dawn::native::GetProcs()"):
        if not re.search(rf" U {re.escape(name)}$", symbols, re.MULTILINE):
            raise ValueError(f"WebNN does not reference {name}")


def check_webnn_link(symbols):
    for kind, name in (
        ("R", "LiteRtAcceleratorImpl"),
        ("T", "litert::ml_drift::CreateDelegate("),
        ("T", "dawnProcSetProcs"),
        ("T", "wgpuCreateInstance"),
        ("T", "dawn::native::GetProcs()"),
        ("T", "dawn::native::GetProcsAutogen()"),
        ("T", "dawn::native::vulkan::Connect("),
        ("T", "dawn::native::opengl::Connect("),
    ):
        pattern = re.escape(name) + ("" if name.endswith("(") else "$")
        if not re.search(f" {kind} {pattern}", symbols, re.MULTILINE) or re.search(
            f" U {pattern}", symbols, re.MULTILINE
        ):
            raise ValueError(f"Missing or unresolved WebNN symbol {name}")


def link_objects(dest, sources, name, check):
    files = [dest / f"{source}.o" for source in sources]
    linked = dest / f"{name}.o"
    subprocess.run(
        ["ld", "-r", "--oformat", "pe-bigobj-x86-64", "-o", linked, *files], check=True
    )
    check(subprocess.check_output(["nm", "-g", "-C", linked], text=True))
    print(f"PASS {name} partial link")


def check_qt_factories(symbols):
    """Check owners as well as duplicate definitions and stale overloads."""
    for name, owner, signature in (
        ("content::CreateWebContentsView", "chromium_overrides", None),
        ("content::GetFontList_SlowBlocking", "font_list_win", "()"),
        (
            "ui::OSExchangeDataProviderFactory::CreateProvider",
            "os_exchange_data_provider_factory",
            "()",
        ),
        ("gpu::CreateVulkanImplementation", "chromium_overrides", "(bool, bool, bool)"),
    ):
        definitions = [
            (obj, line.split(" T ", 1)[1])
            for obj, lines in symbols.items()
            for line in lines.splitlines()
            if f" T {name}(" in line
        ]
        if (
            len(definitions) != 1
            or definitions[0][0] != owner
            or (signature and definitions[0][1] != name + signature)
        ):
            raise ValueError(f"Expected one {name} in {owner}, found {definitions}")
    for constructor in (
        "QtWebEngineCore::WebContentsViewQt::WebContentsViewQt",
        "gpu::VulkanImplementationQt::VulkanImplementationQt",
        "gpu::VulkanImplementationWin32::VulkanImplementationWin32",
    ):
        if f" U {constructor}(" not in symbols["chromium_overrides"]:
            raise ValueError(f"Missing Qt factory reference to {constructor}")


def link_qt_factories(dest):
    files = [dest / f"{name}.o" for name in QT_FACTORIES]
    check_qt_factories(
        {
            obj.stem: subprocess.check_output(["nm", "-g", "-C", obj], text=True)
            for obj in files
        }
    )
    subprocess.run(["ld", "-r", "-o", dest / "qt-factories.o", *files], check=True)
    print("PASS Qt view, font list, drag and drop and Vulkan factories")


def jumbo_command(command, lines, name):
    # Use the target's flags, but compile a single member of the merge action.
    prefix, _, merged = command.rpartition(" -c ")
    if not prefix or not merged.endswith("_jumbo_1.cc"):
        raise ValueError(f"Unexpected jumbo compile rule for {name}")
    candidates = [
        path
        for line in lines
        if line.startswith(f"build {merged} ") and "__jumbo_merge_" in line
        for path in line.partition(" | ")[2].split()
        if path.endswith(f"/{name}.cc")
    ]
    if len(candidates) != 1:
        raise ValueError(f"Missing or ambiguous jumbo input for {name}")
    return f"{prefix} -c {candidates[0]}"


def frontend_rules(out, product):
    """Discover the direct C++ compile edges, including generated sources."""
    return group_rules(out, FRONTENDS[product])


def group_rules(out, group):
    rule = (out / f"obj/{group}.ninja").read_text(encoding="utf-8")
    names = re.findall(
        rf"^build obj/{re.escape(group)}/([^ /]+)\.o: cxx ", rule, re.MULTILINE
    )
    if not names:
        raise ValueError(f"No C++ compile edges in {group}")
    return {name: f"obj/{group}/{name}.o" for name in names}


def jumbo_rules(out):
    """Keep the original merge order and generated sources in each GN unit."""
    rules = {}
    for group in JUMBO_GROUPS:
        rule = (out / f"obj/{group}.ninja").read_text(encoding="utf-8")
        stem = Path(group).name
        path = re.escape(group)
        edges = re.findall(
            rf"^build obj/{path}/(\S+_jumbo_\d+)\.o: cxx (\S+)",
            rule,
            re.MULTILINE,
        )
        expected = {
            (f"{stem}_jumbo_{i}", f"gen/{group}_jumbo_{i}.cc")
            for i in range(1, len(edges) + 1)
        }
        if not edges or set(edges) != expected:
            raise ValueError(f"Missing or inconsistent jumbo compile rules in {group}")
        for name, merged in edges:
            rules[name] = (f"obj/{group}/{name}.o", merged)
    return rules


def jumbo_selection(out, rules, sources):
    """Find each requested member in GN's actual merge order for this build."""
    members = {source: [] for source in sources if "/" in source}
    if not members:
        return sources
    generate(out, [merged for _, merged in rules.values()])
    for name, (_, merged) in rules.items():
        text = (out / merged).read_text(encoding="utf-8")
        for path in re.findall(r'^#include "([^"]+)"', text, re.MULTILINE):
            match = SOURCE.fullmatch(path)
            if match and match[1] in members:
                members[match[1]].append(name)
    for source, units in members.items():
        if len(units) != 1:
            raise ValueError(f"Missing or ambiguous jumbo member {source}: {units}")
    return list(dict.fromkeys(members[s][0] if s in members else s for s in sources))


def compile_rules(out, paths):
    """Read single-object GN commands without scheduling dependencies."""
    targets = list(dict.fromkeys(paths))
    lines = []
    for i in range(0, len(targets), 150):
        lines.extend(
            subprocess.check_output(
                [
                    "ninja",
                    "-C",
                    str(out),
                    "-t",
                    "commands",
                    "-s",
                    *targets[i : i + 150],
                ],
                text=True,
            ).splitlines()
        )
    result = {}
    for line in lines:
        command, marker, path = line.rpartition(" -o ")
        if not marker or path not in targets or " -c " not in command:
            raise ValueError(f"Unrecognized GN rule {line[-180:]}")
        command, count = re.subn(rf" -MD -MF {re.escape(path)}\.d ", " ", command)
        if count != 1 or path in result:
            raise ValueError(f"Unexpected depfile or duplicate object for {path}")
        result[path] = command
    if missing := set(targets) - result.keys():
        raise ValueError(f"Missing GN compile rules for {missing}")
    return result


def chromium_startup_rules(out):
    # Both DLLs compile dllmain.cc and chrome_main_delegate.cc. The latter
    # uses different flags, so keep the two sets of outputs separate.
    rules = {
        name: f"obj/chrome/common/common_lib/{name}.o" for name in CONTENT_CLIENT
    }
    for group in CHROMIUM_DLLS:
        for name, path in group_rules(out, f"chrome/{group}").items():
            rules[f"{group}-{name}"] = path
    return rules


def commands(
    out, product, sources, *, frontend=False, jumbo=False, webnn=False, chromium_startup=False
):
    if chromium_startup:
        rules = chromium_startup_rules(out)
    elif webnn:
        rules = WEBNN_OBJECTS
    elif jumbo:
        units = jumbo_rules(out)
        sources = jumbo_selection(out, units, sources)
        rules = {name: obj for name, (obj, _) in units.items()}
    elif frontend:
        rules = frontend_rules(out, product)
    else:
        rules = {
            name: f"obj/{group}/{name}.o"
            for group, names in PRODUCTS[product].items()
            for name in names
        }
        if product == "qt":
            rules.update(QT_SERVICES)
            rules.update(QT_DEVTOOLS)
            rules.update(QT_EXTENSIONS)
            rules.update(QT_PUSH)
            rules.update(QT_CAPTURE)
            for group, members in QT_JUMBO.items():
                path = f"obj/{group}/{Path(group).name}_jumbo_1.o"
                rules.update(dict.fromkeys(members, path))
    if bad := set(sources) - rules.keys():
        raise ValueError(f"Unknown {product} sources {sorted(bad)}")
    names = sources or list(rules)
    result = compile_rules(out, (rules[name] for name in names))
    entries = {}
    for name in names:
        path = rules[name]
        command = result[path]
        if not jumbo and path.endswith("_jumbo_1.o"):
            with (out / "toolchain.ninja").open(encoding="utf-8") as lines:
                command = jumbo_command(command, lines, name)
        entries[name] = command
    return entries


def generated_headers(out):
    with subprocess.Popen(
        ["ninja", "-C", str(out), "-t", "targets", "all"],
        text=True,
        stdout=subprocess.PIPE,
    ) as ninja:
        headers = {
            line.split(": ", 1)[0]
            for line in ninja.stdout
            if line.startswith("gen/") and (".h:" in line or ".inc:" in line)
        }
        if ninja.wait():
            raise ValueError("Cannot enumerate GN outputs")
    return headers


def missing(deps, headers, command):
    # -MG lists absent includes by spelling. Only request known Ninja
    # outputs under the target's actual include directories, in search order.
    roots = re.findall(r"(?:^| )-I(gen(?:/[^ ]+)?)(?= |$)", command)
    needed = set()
    for name in deps.replace("\\\n", " ").split():
        if name.startswith(("../", "gen/")) or not name.endswith((".h", ".inc")):
            continue
        for root in roots:
            candidate = root.rstrip("/") + "/" + name
            if candidate in headers:
                needed.add(candidate)
                break
    return needed


def generate(out, targets):
    flags = shlex.split(os.environ.get("NINJAFLAGS", "-j2"))
    for i in range(0, len(targets), 100):
        subprocess.run(
            ["ninja", "-C", str(out), *flags, *targets[i : i + 100]], check=True
        )


def prepare(out, entries):
    # -MM -MG can find missing includes only after the source itself
    # exists. Ask GN for the moc, Dawn and Electron-generated sources first.
    generated_sources = sorted(
        source
        for command in entries.values()
        if (source := command.rpartition(" -c ")[2]).startswith("gen/")
    )
    generate(out, generated_sources)
    # The merge script writes include directives before GN generates
    # their contents. Request just the generated C++ members of these units.
    members = set()
    for source in generated_sources:
        if re.search(r"_jumbo_\d+\.cc$", source):
            text = (out / source).read_text(encoding="utf-8")
            members.update(
                re.findall(r'^#include "(gen/[^"]+\.(?:cc|cpp))"', text, re.MULTILINE)
            )
    generate(out, sorted(members))
    headers = generated_headers(out)
    generated = set()
    pending = entries
    while pending:
        batch, retry = set(), {}
        for name, command in pending.items():
            # An absent buildflag header can also cause preprocessing
            # diagnostics. GCC still emits the dependencies it has found.
            scan = subprocess.run(
                command + " -MM -MG",
                check=False,
                cwd=out,
                text=True,
                capture_output=True,
            )
            needed = missing(scan.stdout, headers, command) - generated
            if needed:
                batch.update(needed)
                retry[name] = command
        if not batch:
            break
        targets = sorted(batch)
        print(
            f"Generating {len(targets)} dependencies for {len(retry)} files", flush=True
        )
        generate(out, targets)
        generated.update(batch)
        pending = retry


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("product", choices=PRODUCTS)
    parser.add_argument("out", type=Path, help="GN output directory on UCRT64")
    parser.add_argument(
        "sources",
        nargs="*",
        help="Source basenames, or jumbo unit names or Chromium-relative paths with --jumbo",
    )
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument(
        "--frontend",
        action="store_true",
        help="Select every C++ source in the frontend target",
    )
    selection.add_argument(
        "--jumbo",
        action="store_true",
        help="Select complete jumbo units in the six shared Chromium targets",
    )
    selection.add_argument(
        "--jumbo-regressions",
        action="store_true",
        help="Select the jumbo units containing the known MinGW regressions",
    )
    selection.add_argument(
        "--webnn-dawn",
        action="store_true",
        help="Verify LiteRT's WebNN accelerator and native Dawn procedure table",
    )
    selection.add_argument(
        "--chromium-startup",
        action="store_true",
        help="Link both Windows DLL entry points with their delegates and content client",
    )
    selection.add_argument(
        "--electron-startup",
        action="store_true",
        help="Link the Windows launcher with Electron's browser and Node startup paths",
    )
    selection.add_argument(
        "--qt-factories",
        action="store_true",
        help="Compile and partially link the Qt and Chromium Windows factories",
    )
    selection.add_argument(
        "--qt-services",
        action="store_true",
        help="Compile and partially link Qt profile, sign-in and WebRTC services",
    )
    selection.add_argument(
        "--qt-push",
        action="store_true",
        help="Link Qt profile and notification services with Chromium push messaging",
    )
    selection.add_argument(
        "--qt-extensions",
        action="store_true",
        help="Link Qt's extension providers, generated registries, schemas and handlers",
    )
    selection.add_argument(
        "--qt-capture",
        action="store_true",
        help="Link Qt window capture and WebRTC logging with the Windows capture policy",
    )
    selection.add_argument(
        "--qt-spellcheck",
        action="store_true",
        help="Link Qt's Windows spellcheck host, dictionaries and request handler",
    )
    selection.add_argument(
        "--qt-accessibility",
        action="store_true",
        help="Link Qt and Chromium accessibility factories, WebUI and spellchecking",
    )
    selection.add_argument(
        "--qt-devtools",
        action="store_true",
        help="Compile and partially link Qt's inspector and Chromium DevTools",
    )
    selection.add_argument(
        "--qt-printing",
        action="store_true",
        help="Compile and partially link Qt print management and Chromium print jobs",
    )
    parser.add_argument(
        "--syntax-only",
        action="store_true",
        help="Check C++ without generating objects",
    )
    args = parser.parse_intermixed_args()
    if args.webnn_dawn and (args.sources or args.syntax_only):
        parser.error("--webnn-dawn requires a link without sources or --syntax-only")
    if args.chromium_startup and (
        args.product != "chromium" or args.sources or args.syntax_only
    ):
        parser.error("--chromium-startup requires chromium without sources or --syntax-only")
    if args.electron_startup:
        if args.product != "electron" or args.sources or args.syntax_only:
            parser.error(
                "--electron-startup requires electron without sources or --syntax-only"
            )
        args.sources = list(ELECTRON_STARTUP)
    for flag, sources in (
        ("qt-factories", QT_FACTORIES),
        ("qt-services", QT_SERVICES),
        ("qt-extensions", QT_EXTENSIONS),
        ("qt-push", QT_PUSH),
        ("qt-capture", QT_CAPTURE),
        ("qt-spellcheck", QT_SPELLCHECK),
        ("qt-accessibility", QT_ACCESSIBILITY),
        ("qt-devtools", QT_DEVTOOLS),
        ("qt-printing", QT_PRINTING),
    ):
        if getattr(args, flag.replace("-", "_")):
            if args.product != "qt" or args.sources or args.syntax_only:
                parser.error(f"--{flag} requires qt without sources or --syntax-only")
            args.sources = list(sources)
    if args.jumbo_regressions:
        if args.sources:
            parser.error("--jumbo-regressions takes no additional sources")
        args.jumbo = True
        args.sources = JUMBO_REGRESSIONS
    out = args.out.resolve()
    dest = out / ("syntax-check" if args.syntax_only else "private-check")
    dest.mkdir(exist_ok=True)
    entries = commands(
        out, args.product, args.sources, frontend=args.frontend, jumbo=args.jumbo,
        webnn=args.webnn_dawn, chromium_startup=args.chromium_startup,
    )
    prepare(out, entries)
    if args.qt_extensions:
        check_qt_registries(out)
    failed = []
    for name, command in entries.items():
        with (dest / f"{name}.log").open("w") as log:
            result = subprocess.run(
                command
                + (
                    " -fsyntax-only"
                    if args.syntax_only
                    else f" -o private-check/{name}.o"
                ),
                check=False,
                cwd=out,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        if result.returncode:
            failed.append(name)
        print(name, result.returncode, flush=True)
    mode = "syntax checks" if args.syntax_only else "objects"
    kind = "WebNN" if args.webnn_dawn else "jumbo" if args.jumbo else "frontend"
    if failed:
        raise SystemExit(
            f"Failed {len(failed)}/{len(entries)} {args.product} {kind} {mode}: "
            f"{failed}, see {dest}"
        )
    if args.webnn_dawn:
        graph = dest / "graph_impl_litert.o"
        check_webnn_graph(
            subprocess.check_output(["nm", "-g", "-C", graph], text=True)
        )
        link_objects(dest, WEBNN_OBJECTS, "webnn-dawn", check_webnn_link)
    if args.chromium_startup:
        for group, entry in CHROMIUM_DLLS.items():
            names = [name for name in entries if name.startswith(group + "-")]
            link_objects(
                dest, [*names, *CONTENT_CLIENT], group + "-startup",
                lambda symbols, entry=entry: check_chromium_startup(symbols, entry),
            )
    if args.electron_startup:
        link_objects(
            dest, ELECTRON_STARTUP, "electron-startup", check_electron_startup
        )
    if args.qt_factories:
        link_qt_factories(dest)
    if args.qt_services:
        link_objects(dest, QT_SERVICES, "qt-services", check_qt_services)
    if args.qt_extensions:
        link_objects(dest, QT_EXTENSIONS, "qt-extensions", check_qt_extensions)
    if args.qt_push:
        link_objects(dest, QT_PUSH, "qt-push", check_qt_push)
    if args.qt_capture:
        link_objects(dest, QT_CAPTURE, "qt-capture", check_qt_capture)
    if args.qt_spellcheck:
        link_objects(dest, QT_SPELLCHECK, "qt-spellcheck", check_qt_spellcheck)
    if args.qt_accessibility:
        link_objects(dest, QT_ACCESSIBILITY, "qt-accessibility", check_qt_accessibility)
    if args.qt_devtools:
        link_objects(dest, QT_DEVTOOLS, "qt-devtools", check_qt_devtools)
    if args.qt_printing:
        link_objects(dest, QT_PRINTING, "qt-printing", check_qt_printing)
    print(f"PASS {len(entries)} {args.product} {kind} {mode}")


if __name__ == "__main__":
    main()
