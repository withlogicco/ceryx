local utils = require "ceryx.utils"

-- lsqlite3 sets the sqlite3 global when it loads. Load it here, where NGINX
-- won't warn about it, rather than in a request handler.
require "lsqlite3"

if utils.getenv("CERYX_DISABLE_LETS_ENCRYPT", ""):lower() ~= "true" then
    require "letsencrypt"
end
