{ pkgs }: {
  deps = [
    pkgs.python311
    pkgs.python311Packages.pip
    pkgs.cacert
    pkgs.gcc
    pkgs.libffi
    pkgs.openssl
  ];
}
