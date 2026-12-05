local redis = require "resty.redis"
local utils = require "ceryx.utils"

local prefix = utils.getenv("CERYX_REDIS_PREFIX", "ceryx")
local host = utils.getenv("CERYX_REDIS_HOST", "127.0.0.1")
local port = utils.getenv("CERYX_REDIS_PORT", 6379)
local password = utils.getenv("CERYX_REDIS_PASSWORD", nil)
local timeout = utils.getenv("CERYX_REDIS_TIMEOUT", 100)  -- 100 ms

local exports = {}

function exports.client()
    -- Prepare the Redis client
    ngx.log(ngx.DEBUG, "Preparing Redis client.")

    local red = redis:new()
    red:set_timeout(timeout) 

    local res, err = red:connect(host, port)

    -- End the request if Redis is unreachable
    if not res then
        ngx.log(ngx.ERR, "Could not connect to Redis at ", host, ":", port, ": ", err)
        return ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
    end

    ngx.log(ngx.DEBUG, "Redis client prepared.")

    if password then
        ngx.log(ngx.DEBUG, "Authenticating with Redis.")
        local res, err = red:auth(password)
        if not res then
            ngx.log(ngx.ERR, "Could not authenticate with Redis: ", err)
            return ngx.exit(ngx.HTTP_INTERNAL_SERVER_ERROR)
        end
    end
    ngx.log(ngx.DEBUG, "Authenticated with Redis.")

    return red
end

function exports.hgetall(redisClient, key)
    local arrayValue = redisClient:hgetall(key)
	local value = {}
	local nextKey

	for i, v in ipairs(arrayValue) do
		if i % 2 == 1 then
			nextKey = v
		else
			value[nextKey] = v
		end
	end

	return value
end

exports.prefix = prefix
exports.host = host
exports.port = port
exports.password = password

return exports
