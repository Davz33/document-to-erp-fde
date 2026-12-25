# Host C++ build of the AP match decision table.

CXX ?= c++
CXXFLAGS ?= -O3 -std=c++17 -Wall -Wextra
SRC = src/ap_match.cpp
BIN = ap_match

.PHONY: all clean

all: $(BIN)

$(BIN): $(SRC)
	$(CXX) $(CXXFLAGS) -o $(BIN) $(SRC)

clean:
	rm -f $(BIN)
	rm -rf $(BIN).dSYM
