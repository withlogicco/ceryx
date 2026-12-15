local certificates = require "ceryx.certificates"
local ssl = require "ngx.ssl"
local mtls = require "mtls"
local utils = require "ceryx.utils"

local disable_lets_encrypt = utils.getenv("CERYX_DISABLE_LETS_ENCRYPT", ""):lower() == "true"
local host, host_err = ssl.server_name()

if host_err then
    ngx.log(ngx.ERR, "Could not retrieve SSL Server Name: ", host_err)
    return ngx.exit(ngx.ERROR)
end

if not host then
    ngx.log(ngx.DEBUG, "No SSL Server Name sent. Falling back to default certificate.")
    return
end

mtls.request_client_certificate(host)

local host_certificates = certificates.getCertificatesForHost(host)

--- Whether an intermediate chain is stored with the certificate
-- @param host_certificates Table with certificate and an optional chain
-- @return boolean
local function has_chain(host_certificates)
    local chain = host_certificates["chain"]
    return type(chain) == "string" and chain ~= ""
end

--- Build the full certificate chain as one PEM: the certificate followed by a
-- newline, then the stored intermediate chain, if any. OpenSSL ignores the
-- blank line between the parts and anything after the last block.
-- @param host_certificates Table with certificate and an optional chain
-- @return PEM string
local function build_fullchain(host_certificates)
    local certificate = host_certificates["certificate"]
    local chain = host_certificates["chain"] or ""
    return certificate .. "\n" .. chain
end

if host_certificates ~= nil then
    -- Convert data from PEM to DER, with the intermediate chain after the certificate
    local fullchain = build_fullchain(host_certificates)
    local certificate_der, certificate_der_err = ssl.cert_pem_to_der(fullchain)

    -- A stored chain that does not convert must not stop the certificate from being served
    if not certificate_der and has_chain(host_certificates) then
        ngx.log(
            ngx.WARN,
            "Could not convert the SSL certificate chain for " .. host .. " to DER, "
                .. "serving the certificate without it. Error: " .. (certificate_der_err or "")
        )
        certificate_der, certificate_der_err = ssl.cert_pem_to_der(host_certificates["certificate"])
    end

    if not certificate_der or certificate_der_err then
        ngx.log(ngx.ERR, "Could not convert SSL Certificate to DER. Error: " .. (certificate_der_err or ""))
        ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
    end

    local key_der, key_der_err = ssl.priv_key_pem_to_der(host_certificates["key"])
    if not key_der or key_der_err then
        ngx.log(ngx.ERR, "Could not convert PEM key to DER. Error: " .. (key_der_err or ""))
        ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
    end

    -- Set the certificate information for the current SSL Session
    local ssl_certificate_ok, ssl_certficate_error = ssl.set_der_cert(certificate_der)

    if not ssl_certificate_ok then
        ngx.log(
            ngx.ERR,
            "Could not set the certificate for the current SSL Session. Error: " .. (ssl_certficate_error or "")
        )
        ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
    end

    local ssl_key_ok, ssl_key_error = ssl.set_der_priv_key(key_der)
    if not ssl_key_ok then
        ngx.log(ngx.ERR, "Could not set the key for the current SSL Session. Error: " .. (ssl_key_error or ""))
        ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
    end
else
    ngx.log(ngx.INFO, "No valid SSL certificate has been configured for " .. host .. ".")

    if not disable_lets_encrypt then
        ngx.log(ngx.INFO, "Passing SSL certificate handling for " .. host .. " to Let's Encrypt.")
        require("letsencrypt"):ssl_certificate()
    else
        ngx.log(ngx.INFO, "Let's Encrypt disabled for " .. host .. ". Falling back to default certificate.")
    end
end

ngx.log(ngx.DEBUG, "Completed SSL negotiation for " .. host)
