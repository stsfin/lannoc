//! Windows: mfplat.dll (Media Foundation, for the H.264 encoder) is looked up at the first call and not when the agent starts.
//! Windows Server without Media Foundation and the "N" editions do not have it, and the agent would not start there at all.

fn main() {
    println!("cargo:rerun-if-changed=build.rs");
    let is = |key: &str, want: &str| std::env::var(key).is_ok_and(|v| v == want);
    if is("CARGO_CFG_TARGET_OS", "windows") && is("CARGO_CFG_TARGET_ENV", "msvc") {
        println!("cargo:rustc-link-arg-bins=/DELAYLOAD:mfplat.dll");
        println!("cargo:rustc-link-arg-bins=delayimp.lib");
    }
}
