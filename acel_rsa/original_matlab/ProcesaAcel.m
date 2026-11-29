clc; clear;

% Define la carpeta raíz donde buscar
rootFolder = 'D:\Acel-RegXEst\AVarioseje'; % Cambia esto a la ruta real
% Definir carpetas
workFolder = 'D:\Dia\Acel-RSA';  % Carpeta donde está el ejecutable y se procesan los archivos
rootResultsFolder = 'D:\AreaTrabajo\Resultados'; % Carpeta de resultados

% Asegurar que la carpeta de trabajo y la de resultados existen
if ~exist(workFolder, 'dir')
    mkdir(workFolder);
end
if ~exist(rootResultsFolder, 'dir')
    mkdir(rootResultsFolder);
end

%Indicar donde está el catálogo Sismico
catalogoPath = 'D:\Dia\Acel-RSA\CatalogosRSA.xlsx'; %Ubicación del Catálogo

% Ruta del archivo de registro de resultados
archivoExcel = 'D:\Dia\Acel-RSA\EventosProcesados.xlsx';

% Verificar si el archivo Excel existe
if ~isfile(archivoExcel)
    encabezados = {'Fecha desde Nombre', 'Fecha desde Creación', 'Fecha Trigger Timer', ...
                   'Número de serie', 'Modelo', 'ID de estación', 'Comentario', ...
                   'Inicio de señal', 'Trigger Time', 'Muestras por segundo', ...
                   'Canal 1', 'Canal 2', 'Canal 3', 'Sensor Tipo', ...
                   'Ganancia C1', 'Ganancia C2', 'Ganancia C3', ...
                   'Escala Máx C1', 'Escala Máx C2', 'Escala Máx C3', ...
                   'Sensibilidad C1', 'Sensibilidad C2', 'Sensibilidad C3', ...
                   'Amortiguamiento C1', 'Amortiguamiento C2', 'Amortiguamiento C3', ...
                   'Freq. Natural C1', 'Freq. Natural C2', 'Freq. Natural C3'};

    % Escribir encabezados en la primera fila del Excel
    writecell(encabezados, archivoExcel, 'Sheet', 'Eventos', 'Range', 'A1');
end

% Obtener la última fila con datos en el archivo Excel
[~,~,raw] = xlsread(archivoExcel, 'Eventos');
ultimaFila = size(raw, 1) + 1;

% Matriz para almacenar los datos
registroEventos = {};

% Buscar archivos .evt de manera recursiva
filePattern = fullfile(rootFolder, '**', '*.evt'); % Busca en subcarpetas
evtFiles = dir(filePattern);

% Crear lista de rutas completas de los archivos .evt
evtFilePaths = fullfile({evtFiles.folder}, {evtFiles.name})';

%%%%%%
% Ruta del ejecutable
kw2ascCommand = fullfile(workFolder, 'KW2ASC32.EXE');

% Verificar que el ejecutable existe
if ~exist(kw2ascCommand, 'file')
    error('No se encuentra el ejecutable: %s', kw2ascCommand);
end

% Recorrer cada archivo EVT y procesarlo
for j = 1:length(evtFilePaths)
    evtFile = evtFilePaths{j};
    
    % Obtener la estructura de carpetas relativa al rootFolder
    relativePath = erase(evtFile, rootFolder);
    [subFolder, baseFileName, ~] = fileparts(relativePath);
    
    % Definir nueva ubicación del archivo en la carpeta de trabajo
    workEvtFile = fullfile(workFolder, baseFileName + ".evt");
    
    % Copiar el archivo .evt a la carpeta de trabajo
    copyfile(evtFile, workFolder);
    
    % Verificar que el archivo se copió correctamente
    if exist(workEvtFile, 'file')
        % Crear comando asegurando que es un char válido
        % Construir el comando correctamente sin espacios extra
        % Construcción del comando
        command = sprintf('"%s" "%s" -H', strtrim(kw2ascCommand), strtrim(workEvtFile));

        % Ejecutar y capturar salida
        [status, cmdout] = system(command);

        % Mostrar la salida del comando
        disp(cmdout);

        % Verificar si se generaron los archivos esperados
        hdrFile = strrep(workEvtFile, '.evt', '.HDR');
        if exist(hdrFile, 'file')
            disp('✔ KW2ASC32 ejecutado correctamente. Archivos generados.');
        else
            warning('⚠ Posible error en KW2ASC32. No se generó el archivo HDR.');
        end

        % Definir archivos generados en la carpeta de trabajo
        generatedFiles = {
            baseFileName + ".001", baseFileName + ".002", baseFileName + ".003", ...
            baseFileName + ".HDR", baseFileName + ".SHD"
        };
        
        %  LECTURA DE DATOS DEL EQUIPO Y EVENTO******
        % Ruta del archivo HDR
        hdrFile = strrep(workEvtFile, '.evt', '.HDR');

        % Verificar si el archivo existe
        if exist(hdrFile, 'file')
        % Abrir archivo en modo lectura
            fid = fopen(hdrFile, 'r');
    
            % Leer todas las líneas
            lines = textscan(fid, '%s', 'Delimiter', '\n');
            fclose(fid);
    
            % Convertir a un array de celdas
            lines = lines{1};

            % Buscamos textos en primeras filas
            % Extraer los datos usando expresiones regulares
            fila3=char(lines{3});
            fila4=char(lines{4});
            serialNumber=fila3(end-3:end);
            model=fila4(1:6);
            cini=strfind(fila4,'Stn: ');
            cfin=strfind(fila4,'Site:');
            stationID=fila4(cini+5:cfin-1);
            
            %Busqueda general
            %TEXTOS A BUSCAR EN TODO EL ARCHIVO
            textoBuscadoN0 = 'Comment:';
            textoBuscado1 = 'Event Start Time:';
            textoBuscado2 = 'Event Trigger Time:';
            textoBuscado3 = 'Samples per second:';
            textoBuscado4 = 'Chan ID:';
            textoBuscado5 = 'Sensors:';
            textoBuscado6 = 'Gain:';
            textoBuscado7 = 'Fullscale';
            textoBuscado8 = 'Sensitivity:';
            textoBuscado9 = 'Damping:';
            textoBuscado10 = 'NatFreq:';
            % Inicializamos una variable para el resultado
            valorEncontradoN0 = '';
            valorEncontrado1 = '';
            valorEncontrado2 = '';
            valorEncontrado3 = '';
            valoresEncontrados4 = [];
            valoresEncontrados5 = [];
            valoresEncontrados6 = [];
            valoresEncontrados7 = [];
            valoresEncontrados8 = [];
            valoresEncontrados9 = [];
            valoresEncontrados10 = [];
            % Iterar sobre las líneas del arreglo
            for j = 1:length(lines)
                % Busco si en una linea esta el tecto buscado N0
                if contains(lines{j}, textoBuscadoN0)
                % Extraer la parte del texto después del texto buscado
                valorEncontradoN0 = strrep(lines{j}, textoBuscadoN0, '');
                valorEncontradoN0 = strtrim(valorEncontradoN0); % Eliminar espacios en blanco
                comment=valorEncontradoN0; % Fecha y Hora de Inicio del registro 
                end
                % Buscar si la línea contiene el texto buscado 1
                if contains(lines{j}, textoBuscado1)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado1 = strrep(lines{j}, textoBuscado1, '');
                    valorEncontrado1 = strtrim(valorEncontrado1); % Eliminar espacios en blanco
                    eventStartTime=valorEncontrado1; % Fecha y Hora de Inicio del registro 
                end
                if contains(lines{j}, textoBuscado2)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado2 = strrep(lines{j}, textoBuscado2, '');
                    valorEncontrado2 = strtrim(valorEncontrado2); % Eliminar espacios en blanco
                    triggerTimer=valorEncontrado2; % Fecha y Hora inicio de movimiento 
                end
                if contains(lines{j}, textoBuscado3)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado3 = strrep(lines{j}, textoBuscado3, '');
                    valorEncontrado3 = strtrim(valorEncontrado3); % Eliminar espacios en blanco
                    NMS=str2double(valorEncontrado3); % Muestreo del equipo 
                end
                if contains(lines{j}, textoBuscado4)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado4 = strrep(lines{j}, textoBuscado4, '');
                    valorEncontrado4 = strtrim(valorEncontrado4); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los textos (palabras separadas por comas)
                    valoresEncontrados4 = regexp(valorEncontrado4, '\w+', 'match'); % Encuentra palabras
                    if ~isempty(valoresEncontrados4)
                        nomcanal1 = valoresEncontrados4{1};
                        nomcanal2 = valoresEncontrados4{2};
                        nomcanal3 = valoresEncontrados4{3};
                    else
                        nomcanal1 = 'sdC1'; %Sin definir canal 1
                        nomcanal2 = 'sdC2'; %Sin definir canal 2
                        nomcanal3 = 'sdC3'; %Sin definir canal 3
                    end    
                end
                if contains(lines{j}, textoBuscado5)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado5 = strrep(lines{j}, textoBuscado5, '');
                    valorEncontrado5 = strtrim(valorEncontrado5); % Eliminar espacios en blanco
                    tiposensor=valorEncontrado5; % Tipo de sensor del equipo 
                end
                if contains(lines{j}, textoBuscado6)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado6 = strrep(lines{j}, textoBuscado6, '');
                    valorEncontrado6 = strtrim(valorEncontrado6); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los números
                    numerosEncontrados6 = sscanf(valorEncontrado6, '%d'); % Asigno números en formato char a texto
                    % Convirtiendo en números dentro de un arreglo
                    GainC1 = numerosEncontrados6(1);
                    GainC2 = numerosEncontrados6(2);
                    GainC3 = numerosEncontrados6(3);
                end
                if contains(lines{j}, textoBuscado7)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado7 = strrep(lines{j}, textoBuscado7, '');
                    valorEncontrado7 = strtrim(valorEncontrado7); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los números
                    numerosEncontrados7 = regexp(valorEncontrado7, '\d+\.\d+', 'match'); % Encuentra números decimales
                    % Convertir de texto a números
                    numerosEncontrados7 = str2double(numerosEncontrados7); % Convertir a valores numéricos
                    fullscC1 = numerosEncontrados7(1);
                    fullscC2 = numerosEncontrados7(2);
                    fullscC3 = numerosEncontrados7(3);
                end
                if contains(lines{j}, textoBuscado8)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado8 = strrep(lines{j}, textoBuscado8, '');
                    valorEncontrado8 = strtrim(valorEncontrado8); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los números
                    numerosEncontrados8 = regexp(valorEncontrado8, '\d+\.\d+', 'match'); % Encuentra números decimales
                    % Convertir de texto a números
                    numerosEncontrados8 = str2double(numerosEncontrados8); % Convertir a valores numéricos
                    SensitiC1 = numerosEncontrados8(1);
                    SensitiC2 = numerosEncontrados8(2);
                    SensitiC3 = numerosEncontrados8(3);
                end
                if contains(lines{j}, textoBuscado9)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado9 = strrep(lines{j}, textoBuscado9, '');
                    valorEncontrado9 = strtrim(valorEncontrado9); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los números
                    numerosEncontrados9 = regexp(valorEncontrado9, '\d+\.\d+', 'match'); % Encuentra números decimales
                    % Convertir de texto a números
                    numerosEncontrados9 = str2double(numerosEncontrados9); % Convertir a valores numéricos
                    DampC1 = numerosEncontrados9(1);
                    DampC2 = numerosEncontrados9(2);
                    DampC3 = numerosEncontrados9(3);            
                end
                if contains(lines{j}, textoBuscado10)
                    % Extraer la parte del texto después del texto buscado
                    valorEncontrado10 = strrep(lines{j}, textoBuscado10, '');
                    valorEncontrado10 = strtrim(valorEncontrado10); % Eliminar espacios en blanco
                    % Usar una expresión regular para extraer los números
                    numerosEncontrados10 = regexp(valorEncontrado10, '\d+\.\d+', 'match'); % Encuentra números decimales
                    % Convertir de texto a números
                    numerosEncontrados10 = str2double(numerosEncontrados10); % Convertir a valores numéricos
                    NatFreqC1 = numerosEncontrados10(1);
                    NatFreqC2 = numerosEncontrados10(2);
                    NatFreqC3 = numerosEncontrados10(3);            
                    break; % Salir del bucle una vez encontrado
                end
            end

            % Cambio de formato Fecha Hora triggerTimer
            % Extraer fecha y hora
            tokens = regexp(triggerTimer, '(\d+)/(\d+)/(\d+) \(\d+\) (\d+):(\d+):', 'tokens');
            tokens = tokens{1}; % Convertir celda a array
            % Construir formato deseado
            eventoIndex = sprintf('%04d%02d%02d%02d%02d00', str2double(tokens{3}), str2double(tokens{1}), str2double(tokens{2}), str2double(tokens{4}), str2double(tokens{5}));
           
            disp(['Índice del evento: ', eventoIndex]);
           
            % OBTENCIÓN DE FECHA Y HORA DE EVENTO POR NOMBRE Y FECHA HORA
            % DE CRACIÓN
            % Obtener fecha de creación del archivo
            
            fileInfo = dir(evtFile);
            fechaCreacion = fileInfo.datenum;  % Fecha en formato MATLAB
            fechaCreacionStr = datestr(fechaCreacion, 'yyyymmddHHMM00');

            % Obtener fecha desde el nombre del archivo
            [filepath, nombreArchivo, ext] = fileparts(evtFile);

            % Verificar si el nombre cumple con el formato yyyymmddHHMM.evt
            patronNombre = '^\d{12}$';  % 12 dígitos numéricos
            if length(nombreArchivo) == 12 && ~isempty(regexp(nombreArchivo, patronNombre, 'once'))
                fechaDesdeNombre = [nombreArchivo, '00']; % Convertir al formato requerido
            else
                fechaDesdeNombre = 'No válida'; % Indica que el nombre no tiene el formato esperado
            end

            % Mostrar la información extraída
            %disp('--- Datos extraídos del archivo .HDR ---');
            %disp(['Número de serie: ', serialNumber]);
            %disp(['Modelo: ', model]);
            %disp(['ID de estación: ', stationID]);
            %disp(['Comentario: ', comment]);
            %disp(['Inicio de señal: ', eventStartTime]);
            %disp(['Trigger Time: ', triggerTimer]);
            %disp(['Muestras por segundo: ', num2str(NMS)]);
            %disp(['Canales: ', nomcanal1, ' ', nomcanal2, ' ', nomcanal3]);
            %disp(['Sensores: ', tiposensor]);
            %disp(['Ganancia: ', num2str(GainC1), ' ', num2str(GainC2), ' ', num2str(GainC3)]);
            %disp(['Escala máxima: ', num2str(fullscC1), 'V ', num2str(fullscC2), 'V ', num2str(fullscC3), 'V']);
            %disp(['Sensibilidad: ', num2str(SensitiC1), 'V/g ', num2str(SensitiC2), 'V/g ', num2str(SensitiC3),'V/g']);
            %disp(['Amortiguamiento: ', num2str(DampC1), ' ', num2str(DampC2), ' ', num2str(DampC3)]);
            %disp(['Frecuencia natural: ', num2str(NatFreqC1), 'Hz ', num2str(NatFreqC2), 'Hz ',num2str(NatFreqC3), 'Hz']);
            %fprintf('Fecha Trigger Timer: %s\n', eventoIndex);
            %fprintf('Fecha desde Creación: %s\n', fechaCreacionStr);
            %fprintf('Fecha desde Nombre: %s\n', fechaDesdeNombre);
        else
            error('El archivo HDR no existe: %s', hdrFile);
        end
        % FIN LECTURA DE DATOS DEL EQUIPO Y EVENTO *****
    else
        fprintf('Error: No se pudo copiar %s a %s\n', evtFile, workEvtFile);
    end
    %PREPARO INFORMACIÓN PARA GUARDAR
    % Guardo datos
    datosRegistro = {fechaDesdeNombre, fechaCreacionStr, eventoIndex, serialNumber, model, ...
                 stationID, comment, eventStartTime, triggerTimer, NMS, ...
                 nomcanal1, nomcanal2, nomcanal3, tiposensor, ...
                 GainC1, GainC2, GainC3, fullscC1, fullscC2, fullscC3, ...
                 SensitiC1, SensitiC2, SensitiC3, DampC1, DampC2, DampC3, ...
                 NatFreqC1, NatFreqC2, NatFreqC3};
    registroEventos = [registroEventos; datosRegistro];
    
    
     % Eliminar archivos generados
    
     extensiones = {'.001', '.002', '.003', '.HDR', '.SHD', '.EVT' };
        for j = 1:length(extensiones)
            archivoAEliminar = fullfile(workFolder, [baseFileName extensiones{j}]);
            if isfile(archivoAEliminar)
               % Construcción del comando
               command = sprintf('Del "%s"', strtrim(archivoAEliminar));
               % Ejecutar y capturar salida
               [status, cmdout] = system(command);
        
            end
        end


end

% Escribir la matriz completa en Excel
writecell(registroEventos, archivoExcel, 'Sheet', 'Eventos', 'Range', ['A' num2str(ultimaFila)]);

fprintf('Proceso completado. Se han registrado %d eventos en el archivo Excel.\n', size(registroEventos, 1));
