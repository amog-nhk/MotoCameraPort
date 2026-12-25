# Inherited makefiles may be evaluated before the final product variables exist.
# Run scripts/check.py --baseline against the staged product before opting in.
ifneq ($(strip $(PRODUCT_DEVICE)),)
  ifneq ($(strip $(PRODUCT_DEVICE)),roadstr)
    $(error MotoCameraPort requires PRODUCT_DEVICE=roadstr)
  endif
endif
ifneq ($(strip $(PLATFORM_SDK_VERSION)),37)
  $(error MotoCameraPort needs an Android 17 SDK 37 product)
endif

_roadstr_motocam := vendor/motorola/motocamera
_roadstr_mc_files := \
    product/etc/permissions/com.motorola.camera5.roadstr.xml \
    product/etc/permissions/com.motorola.camera5.xml \
    product/etc/permissions/privapp-permissions-com.motorola.camera5.xml \
    product/priv-app/MotCamera5/MotCamera5.apk \
    system/etc/permissions/com.motorola.motosignature.xml \
    system/framework/com.motorola.motosignature.jar
_roadstr_mc_missing := $(strip $(foreach f,$(_roadstr_mc_files), \
    $(if $(wildcard $(_roadstr_motocam)/proprietary/$(f)),,$(f))))
_roadstr_mc_archives := $(wildcard $(_roadstr_motocam)/roadstr-camera-inputs-*.tar)
ifneq ($(word 2,$(_roadstr_mc_archives)),)
  $(error MotoCameraPort found multiple TARs. Keep one reviewed archive in $(_roadstr_motocam))
endif
ifeq ($(_roadstr_mc_archives),)
ifneq ($(_roadstr_mc_missing),)
  $(error MotoCameraPort missing $(words $(_roadstr_mc_missing)) input(s) under $(_roadstr_motocam)/proprietary/ \
      [$(_roadstr_mc_missing)]. Place roadstr-camera-inputs-A171WRH.35-24.tar in $(_roadstr_motocam)/ or run python3 $(_roadstr_motocam)/scripts/extract.py ARCHIVE \
      with the RETIN A171WRH.35-24 ZIP. See $(_roadstr_motocam)/docs/integration.md)
endif
endif
_roadstr_mc_archives :=
_roadstr_mc_missing :=
PRODUCT_SOONG_NAMESPACES += vendor/motorola/motocamera
# Explicit partition owners also cover products that trim transitive packages.
PRODUCT_PACKAGES += \
    MotCamera5 \
    com.motorola.motosignature \
    roadstr_motocamera_library_xml \
    roadstr_motocamera_feature \
    roadstr_motocamera_device_feature \
    roadstr_motocamera_privapp \
    roadstr_motocamera_single_display
_roadstr_mc_files :=
_roadstr_motocam :=
