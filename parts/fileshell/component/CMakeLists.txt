idf_component_register(SRCS "cf_fileshell.c" INCLUDE_DIRS "include"
                       PRIV_REQUIRES spiffs vfs mbedtls esp_driver_uart esp_driver_usb_serial_jtag)
