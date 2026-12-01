# Conan profile of the reference build, used for both host and build contexts.
# Based on upstream ci/conan/profiles/manylinux2014.x86_64.profile without the
# manylinux-specific os.libc settings.
[settings]
arch=x86_64
os=Linux
build_type=Release
compiler=clang
compiler.version=18
compiler.libcxx=libstdc++11
compiler.cppstd=20

[buildenv]
CC=clang-18
CXX=clang++-18

[conf]
tools.build:compiler_executables={"c": "clang-18", "cpp": "clang++-18"}
tools.cmake.cmaketoolchain:generator=Ninja
