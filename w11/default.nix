{
  perSystem = { pkgs, ... }: {
    devShells.w11 = pkgs.callPackage ./shell.nix { inherit pkgs; };
  };
}
