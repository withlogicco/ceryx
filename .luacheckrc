-- luacheck configuration for src/nginx/lualib: `luacheck src/nginx/lualib`.
std = "ngx_lua"

-- Global variables only (setting, mutating or reading undefined globals):
-- no module may write to _G (https://github.com/withlogicco/ceryx/issues/82).
only = {"1"}
