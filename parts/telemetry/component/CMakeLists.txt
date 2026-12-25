idf_component_register(SRCS "cf_telemetry.c" INCLUDE_DIRS "include"
                       PRIV_REQUIRES esp_timer esp_hw_support esp_wifi esp_driver_uart esp_driver_usb_serial_jtag vfs)
