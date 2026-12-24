return {
  {
    "mfussenegger/nvim-dap",
    cmd = { "DapContinue", "DapToggleBreakpoint", "DapStepOver", "DapStepInto", "DapStepOut", "DapTerminate" },
    dependencies = {
      "nvim-neotest/nvim-nio",
      "rcarriga/nvim-dap-ui",
    },
    config = function()
      local dap = require("dap")
      local dapui = require("dapui")
      dapui.setup()

      local codelldb_bin = vim.fn.stdpath("data") .. "/mason/bin/codelldb"
      if vim.fn.has("win32") == 1 then
        codelldb_bin = codelldb_bin .. ".cmd"
      end
      local codelldb_cmd = vim.fn.executable(codelldb_bin) == 1 and codelldb_bin or "codelldb"

      if vim.fn.executable(codelldb_cmd) == 1 then
        dap.adapters.codelldb = {
          type = "server",
          port = "${port}",
          executable = {
            command = codelldb_cmd,
            args = { "--port", "${port}" },
          },
        }
      end

      dap.configurations.c = {
        {
          type = "codelldb",
          name = "codelldb",
          request = "launch",
          program = function()
            return vim.fn.input("path to exe: ", vim.fn.getcwd() .. "/build", "file")
          end,
          cwd = function()
            return vim.fn.input("cwd: ", vim.fn.getcwd() .. "/build", "file")
          end,
          stopOnEntry = false
        }
      }

      dap.listeners.before.attach.dapui_config = function()
        dapui.open()
      end
      dap.listeners.before.launch.dapui_config = function()
        dapui.open()
      end
      dap.listeners.before.event_terminated.dapui_config = function()
        dapui.close()
      end
      dap.listeners.before.event_exited.dapui_config = function()
        dapui.close()
      end
    end
  },
}
