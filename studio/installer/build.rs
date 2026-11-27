fn main() {
    println!("cargo:rerun-if-changed=release.json");
    tauri_build::build()
}
