{ pkgs ? import <nixpkgs> {} }:
(import ./nix/mk-toolkit.nix {
  inherit pkgs;
  manifest = import ./tools.nix;
}).package
