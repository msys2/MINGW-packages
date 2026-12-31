# GCC/Clang makefile for WinSparkle
# Copyright (C) 2015, 2016 Renato Silva
# This file is licensed under the same terms as WinSparkle

WX_CONFIG ?= wx-config-3.4

CXXFLAGS ?= -O2 -pipe
CFLAGS ?= -O2 -pipe
BASE_FLAGS = -mthreads -D_WIN32_WINNT=0x0A00 -DUNICODE -D_UNICODE -DBUILDING_WIN_SPARKLE \
             -I../include -I../3rdparty/ed25519/src
WX_CXXFLAGS := $(shell $(WX_CONFIG) --cflags)

CXX_SOURCES := $(filter-out winsparkle-tool.cpp, $(wildcard *.cpp))
C_SOURCES   := $(wildcard ../3rdparty/ed25519/src/*.c)
OBJECTS     := $(CXX_SOURCES:.cpp=.o) $(notdir $(C_SOURCES:.c=.o))

all: static dll

translations:
	@for file in ../translations/*.po; do \
		msgfmt $$file -o "$${file/%po/mo}"; \
	done
	windres ../translations/translations.rc -O coff -o translations.res

%.o: %.cpp
	$(CXX) -std=c++17 $(CXXFLAGS) $(BASE_FLAGS) $(WX_CXXFLAGS) -c $< -o $@

%.o: ../3rdparty/ed25519/src/%.c
	$(CC) $(CFLAGS) $(BASE_FLAGS) -c $< -o $@

static: $(OBJECTS)
	ar rcs libwinsparkle.a $(OBJECTS)

dll: $(OBJECTS) translations
	$(CXX) -shared -mthreads -o libwinsparkle.dll $(OBJECTS) translations.res \
		-Wl,--out-implib,libwinsparkle.dll.a \
		$(shell $(WX_CONFIG) --libs core,webview) \
		-lexpat -lcrypto -lssl -lcrypt32 -lwininet -lversion -lshlwapi -lcomctl32 -lole32 -loleaut32 -lrpcrt4 -luuid
