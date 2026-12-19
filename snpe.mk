# Opt-in experiment only. Inherit immediately after motocamera.mk.
_roadstr_snpe := vendor/motorola/motocamera/proprietary/snpe
$(foreach f,Android.bp libSNPE.so libc++_shared.so,$(if $(wildcard $(_roadstr_snpe)/$(f)),,$(error Run scripts/snpe.py --prepare with a reviewed local SNPE runtime first)))
PRODUCT_PACKAGES += roadstr_motocamera_snpe roadstr_motocamera_snpe_link
_roadstr_snpe :=
