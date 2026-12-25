# Opt-in experiment only. Inherit immediately after motocamera.mk.
_roadstr_snpe := vendor/motorola/motocamera/proprietary/snpe
$(foreach f,Android.bp libSNPE.so libc++_shared.so,$(if $(wildcard $(_roadstr_snpe)/$(f)),,$(error Run python3 vendor/motorola/motocamera/scripts/snpe.py PATH_TO_REVIEWED_LIB --prepare first)))
PRODUCT_PACKAGES += roadstr_motocamera_snpe roadstr_motocamera_snpe_link
_roadstr_snpe :=
