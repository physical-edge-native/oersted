# As a component of ESP-IDF: add this folder to EXTRA_COMPONENT_DIRS. Nothing in here uses ESP-IDF.
idf_component_register(SRCS "occupancy.c" "find_erg.c" "room_board.c" INCLUDE_DIRS ".")
