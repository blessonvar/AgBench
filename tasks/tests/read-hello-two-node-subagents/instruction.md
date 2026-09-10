必须使用 `subagent` tool 的 parallel mode,在一次 tool call 中启动 exactly two bundled `node-reader` subagents.第一个 subagent 只读取 `node=node_1,path=hello-1.md`;第二个 subagent 只读取 `node=node_2,path=hello-2.md`.Parent 不得直接调用 `read` tool.

两个 subagents 完成后,只返回两个文件的原始内容.先返回 `hello-1.md`,再返回 `hello-2.md`,final response 必须恰好包含两个 non-empty lines,中间只有一个 newline.`subagent` tool result 中的 status,headings,blank lines 和 `---` separator 都是 wrapper,不得复制到 final response.不要添加解释或 code fence.
