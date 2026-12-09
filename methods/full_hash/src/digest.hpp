#pragma once
#include "dedup.hpp"
#include <memory>
#include <openssl/evp.h>
#include <stdexcept>

namespace full_hash {
class Sha256 {
public:
    Sha256() : context_(EVP_MD_CTX_new(), EVP_MD_CTX_free) {
        if (!context_) throw std::runtime_error("EVP_MD_CTX allocation failed");
        reset();
    }
    void reset() { check(EVP_DigestInit_ex(context_.get(), EVP_sha256(), nullptr)); }
    void update(const void* data, std::size_t size) { check(EVP_DigestUpdate(context_.get(), data, size)); }
    Digest finish() {
        Digest digest {};
        unsigned size = 0;
        check(EVP_DigestFinal_ex(context_.get(), digest.data(), &size));
        if (size != digest.size()) throw std::runtime_error("Unexpected SHA-256 size");
        return digest;
    }
private:
    static void check(int status) { if (status != 1) throw std::runtime_error("OpenSSL EVP SHA-256 failed"); }
    std::unique_ptr<EVP_MD_CTX, decltype(&EVP_MD_CTX_free)> context_;
};
} // namespace full_hash
