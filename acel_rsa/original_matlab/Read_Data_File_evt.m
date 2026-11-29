function Read_Data_File_evt(ruta_base,ruta_ejecutable,catalogo_file,archivoExcel)
% clc; clear;
% Configuración de la ruta base
%ruta_base = 'D:\AreaTrabajo\AVarioseje';
%ruta_ejecutable = 'D:\AreaTrabajo\Acel-RegXEst\KW2ASC32.EXE';
%catalogo_file = 'D:\Dia\Acel-RSA\CatalogosRSA.xlsx';
% Ruta del archivo de registro de resultados
%archivoExcel = 'D:\Dia\Acel-RSA\EventosProcesados.xlsx';

% Ruta del archivo Excel con referencia de estaciones
archivo_excel = 'ReferenciasEstacionesAcel.xlsx';
hoja = 'refestaciones';
% Cargar la tabla con la referencia de las estaciones
datos_excel = readtable(archivo_excel, 'Sheet', hoja);

% Obtener la lista de estaciones
estaciones = dir(ruta_base);
estaciones = estaciones([estaciones.isdir]); % Solo directorios
estaciones = estaciones(~ismember({estaciones.name}, {'.', '..'})); % Quitar '.' y '..'


% Verificar si el archivo Excel existe
if ~isfile(archivoExcel)
    encabezados = {'Fecha desde Nombre', 'Fecha desde Creación', 'Fecha Trigger Timer', ...
                   'Directorio', 'Número de serie', 'Modelo', 'ID de estación', 'Comentario', ...
                   'Inicio de señal', 'Trigger Time', 'Muestras por segundo', ...
                   'Canal 1', 'Canal 2', 'Canal 3', 'Sensor Tipo', ...
                   'Ganancia C1', 'Ganancia C2', 'Ganancia C3', ...
                   'Escala Máx C1', 'Escala Máx C2', 'Escala Máx C3', ...
                   'Sensibilidad C1', 'Sensibilidad C2', 'Sensibilidad C3', ...
                   'Amortiguamiento C1', 'Amortiguamiento C2', 'Amortiguamiento C3', ...
                   'Freq. Natural C1', 'Freq. Natural C2', 'Freq. Natural C3', 'Evento Encontrado'};

    % Escribir encabezados en la primera fila del Excel
    writecell(encabezados, archivoExcel, 'Sheet', 'Eventos', 'Range', 'A1');
end

% Obtener la última fila con datos en el archivo Excel
[~,~,raw] = xlsread(archivoExcel, 'Eventos'); 
ultimaFila = size(raw, 1) + 1;

% Matriz para almacenar los datos
registroEventos = {};
% Recorrer cada estación
eventos_procesados = {};
eventos_no_ubicados = {};

for i = 1:length(estaciones)
    ruta_estacion = fullfile(ruta_base, estaciones(i).name);
    direstacion = sprintf('%s',estaciones(i).name);
    % Obtener los años dentro de cada estación
    anios = dir(ruta_estacion);
    anios = anios([anios.isdir]); % Solo directorios
    anios = anios(~ismember({anios.name}, {'.', '..'})); % Quitar '.' y '..'

    for j = 1:length(anios)
        ruta_anio = fullfile(ruta_estacion, anios(j).name);
        archivos_evt = dir(fullfile(ruta_anio, '*.EVT'));

        for k = 1:length(archivos_evt)
            archivo_evt = fullfile(ruta_anio, archivos_evt(k).name);
            
            % OBTENER FECHA Y HORA DESDE EL NOMBRE DEL ARCHIVO
            [filepath, nombreArchivo, ext] = fileparts(archivo_evt);
            % Verificar si el nombre cumple con el formato yyyymmddHHMM.evt
            patronNombre = '^\d{12}$';  % 12 dígitos numéricos
            if length(nombreArchivo) == 12 && ~isempty(regexp(nombreArchivo, patronNombre, 'once'))
                    fechaDesdeNombre = [nombreArchivo, '00']; % Convertir al formato requerido
                    fechahorabuscar = fechaDesdeNombre;
                else
                    fechaDesdeNombre = 'No válida'; % Indica que el nombre no tiene el formato esperado
            end
            

            
            %Antes de Generar archivos y leer datos defino referencias a buscar
            % en el archivo HDR y pongo en blanco variables de resultados
            %TEXTOS A BUSCAR EN ARCHIVO HDR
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
            serialNumber= ''; %#ok<NASGU>
            model = ''; %#ok<NASGU>
            stationID = ''; %#ok<NASGU>
            comment = '';
            eventStartTime = '';
            triggerTimer = '';
            NMS=0;
            nomcanal1 = '';
            nomcanal2 = '';
            nomcanal3 = '';
            tiposensor = '';
            GainC1=0;
            GainC2=0;
            GainC3=0;
            fullscC1=0;
            fullscC2=0;
            fullscC3=0;
            SensitiC1=0;
            SensitiC2=0;
            SensitiC3=0;
            DampC1=0;
            DampC2=0;
            DampC3=0;
            NatFreqC1=0;
            NatFreqC2=0;
            NatFreqC3=0;

            % Ejecutar KW2ASC32.EXE para generar archivo HDR
            comando = sprintf('%s %s -H', ruta_ejecutable, archivo_evt);
            [status, cmdout] = system(comando);
            
            % LEER DTOS DE ARCHIVO .HDR
            
            %  LECTURA DE DATOS DEL EQUIPO Y EVENTO******
            %  Ruta del archivo HDR
            hdrFile = strrep(archivo_evt, '.EVT', '.HDR');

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
                
                % Iterar sobre las líneas del arreglo
                for m = 1:length(lines)
                    % Busco si en una linea esta el tecto buscado N0
                    if contains(lines{m}, textoBuscadoN0)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontradoN0 = strrep(lines{m}, textoBuscadoN0, '');
                        valorEncontradoN0 = strtrim(valorEncontradoN0); % Eliminar espacios en blanco
                        comment=valorEncontradoN0; % Fecha y Hora de Inicio del registro 
                    end
                    % Buscar si la línea contiene el texto buscado 1
                    if contains(lines{m}, textoBuscado1)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado1 = strrep(lines{m}, textoBuscado1, '');
                        valorEncontrado1 = strtrim(valorEncontrado1); % Eliminar espacios en blanco
                        eventStartTime=valorEncontrado1; % Fecha y Hora de Inicio del registro 
                    end
                    if contains(lines{m}, textoBuscado2)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado2 = strrep(lines{m}, textoBuscado2, '');
                        valorEncontrado2 = strtrim(valorEncontrado2); % Eliminar espacios en blanco
                        triggerTimer=valorEncontrado2; % Fecha y Hora inicio de movimiento 
                    end
                    if contains(lines{m}, textoBuscado3)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado3 = strrep(lines{m}, textoBuscado3, '');
                        valorEncontrado3 = strtrim(valorEncontrado3); % Eliminar espacios en blanco
                        NMS=str2double(valorEncontrado3); % Muestreo del equipo 
                    end
                    if contains(lines{m}, textoBuscado4)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado4 = strrep(lines{m}, textoBuscado4, '');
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
                    if contains(lines{m}, textoBuscado5)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado5 = strrep(lines{m}, textoBuscado5, '');
                        valorEncontrado5 = strtrim(valorEncontrado5); % Eliminar espacios en blanco
                        tiposensor=valorEncontrado5; % Tipo de sensor del equipo 
                    end
                    if contains(lines{m}, textoBuscado6)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado6 = strrep(lines{m}, textoBuscado6, '');
                        valorEncontrado6 = strtrim(valorEncontrado6); % Eliminar espacios en blanco
                        % Usar una expresión regular para extraer los números
                        numerosEncontrados6 = sscanf(valorEncontrado6, '%d'); % Asigno números en formato char a texto
                        % Convirtiendo en números dentro de un arreglo
                        GainC1 = numerosEncontrados6(1);
                        GainC2 = numerosEncontrados6(2);
                        GainC3 = numerosEncontrados6(3);
                    end
                    if contains(lines{m}, textoBuscado7)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado7 = strrep(lines{m}, textoBuscado7, '');
                        valorEncontrado7 = strtrim(valorEncontrado7); % Eliminar espacios en blanco
                        % Usar una expresión regular para extraer los números
                        numerosEncontrados7 = regexp(valorEncontrado7, '\d+\.\d+', 'match'); % Encuentra números decimales
                        % Convertir de texto a números
                        numerosEncontrados7 = str2double(numerosEncontrados7); % Convertir a valores numéricos
                        fullscC1 = numerosEncontrados7(1);
                        fullscC2 = numerosEncontrados7(2);
                        fullscC3 = numerosEncontrados7(3);
                    end
                    if contains(lines{m}, textoBuscado8)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado8 = strrep(lines{m}, textoBuscado8, '');
                        valorEncontrado8 = strtrim(valorEncontrado8); % Eliminar espacios en blanco
                        % Usar una expresión regular para extraer los números
                        numerosEncontrados8 = regexp(valorEncontrado8, '\d+\.\d+', 'match'); % Encuentra números decimales
                        % Convertir de texto a números
                        numerosEncontrados8 = str2double(numerosEncontrados8); % Convertir a valores numéricos
                        SensitiC1 = numerosEncontrados8(1);
                        SensitiC2 = numerosEncontrados8(2);
                        SensitiC3 = numerosEncontrados8(3);
                    end
                    if contains(lines{m}, textoBuscado9)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado9 = strrep(lines{m}, textoBuscado9, '');
                        valorEncontrado9 = strtrim(valorEncontrado9); % Eliminar espacios en blanco
                        % Usar una expresión regular para extraer los números
                        numerosEncontrados9 = regexp(valorEncontrado9, '\d+\.\d+', 'match'); % Encuentra números decimales
                        % Convertir de texto a números
                        numerosEncontrados9 = str2double(numerosEncontrados9); % Convertir a valores numéricos
                        DampC1 = numerosEncontrados9(1);
                        DampC2 = numerosEncontrados9(2);
                        DampC3 = numerosEncontrados9(3);            
                    end
                    if contains(lines{m}, textoBuscado10)
                        % Extraer la parte del texto después del texto buscado
                        valorEncontrado10 = strrep(lines{m}, textoBuscado10, '');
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
                if ~isempty(tokens)
                    tokens = tokens{1}; % Convertir celda a array solo si no está vacío
                    % Construir formato deseado
                    eventoIndex = sprintf('%04d%02d%02d%02d%02d00', str2double(tokens{3}), str2double(tokens{1}), str2double(tokens{2}), str2double(tokens{4}), str2double(tokens{5}));
                else
                    evento_encontrado = 'Error lectura de datos';
                end
              
                
            else
                error('El archivo HDR no existe: %s', hdrFile);
            end


            % BUSQUEDA EN CATÁLOGO
          
            try
                catalogo = readtable(catalogo_file);
            catch
                fprintf('Error al leer el catálogo. Cierra el archivo si está abierto.\n');
                return;
            end
            %ANTES DE BUSCAR, REVISAR QUE FECHA Y HORA SE UTILIZA
            % OBTENER FECHA Y HORA DE EVENTO POR FECHA Y HORA DE CREACIÓN
            fileInfo = dir(archivo_evt);
            fechaCreacion = fileInfo.datenum;  % Fecha en formato MATLAB
            fechaCreacionStr = datestr(fechaCreacion, 'yyyymmddHHMM00');
            if strcmp(fechaDesdeNombre, 'no válida')
                % USAR FECHA DE TRIGGER, SOLO SI TIENE AÑO VALIDO
                veranioTRI = eventoIndex(1:4);
                if str2double(veranioTRI) > 1990
                    fechahorabuscar = eventoIndex;
                else
                    veranioCRE = fechaCreacionStr(1:4);
                    if str2double(veranioCRE) > 1990
                        fechahorabuscar = fechaCreacionStr;
                    else
                        fechahorabuscar = eventoIndex;
                        evento_encontrado ='Fecha y Hora Incorrecta';%#ok<NASGU>
                    end
                end
            end

            % Buscar el índice en el catálogo
            idx = find(strcmp(catalogo{:,1}, fechahorabuscar));
            
            if ~isempty(idx)
                % Extraer datos del catálogo
                datos_evento = catalogo(idx, [8,9,10,16,17,18]);
                evento_encontrado = sprintf('Lat.: %.2f Long.: %.2f Prof.: %.0f Magn.: %.1f %s Fuente: %s', ...
                        datos_evento{1,1}, datos_evento{1,2}, datos_evento{1,3}, datos_evento{1,4}, datos_evento{1,5}{1}, datos_evento{1,6}{1});
            else
                %busco en un rango + - 5minutos
                % Convertir a un objeto datetime
                fecha_dt = datetime(fechahorabuscar, 'InputFormat', 'yyyyMMddHHmmss', 'Format', 'yyyyMMddHHmm00');
                % Sumar 5 minutos
                fechalimiteSuperior = fecha_dt + minutes(5);
                % Restar 3 minutos
                fechalimiteInferior = fecha_dt - minutes(5);

                % Convertir nuevamente al formato requerido
                formlimiteSuperior = datestr(fechalimiteSuperior, 'yyyymmddHHMM00');
                formlimiteInferior = datestr(fechalimiteInferior, 'yyyymmddHHMM00');

                % Calcular los límites de búsqueda (±3 minutos)
                limiteInferior = str2double(formlimiteInferior); % 3 minutos antes
                limiteSuperior = str2double(formlimiteSuperior); % 3 minutos después

                % Cargar primera columna de la tabla del catálogo
                columnaFechas = catalogo{:, 1}; % Extraer la primera columna (suponiendo que es numérica)

                filasCoincidencia = find(columnaFechas >= limiteInferior & columnaFechas <= limiteSuperior);

                % Mostrar los resultados
                if ~isempty(filasCoincidencia)
                    disp('Se encontraron los siguientes eventos en el rango de ±3 minutos:');
                    disp(catalogo(filasCoincidencia, :)); % Muestra las filas completas de la tabla
                    % Preguntar si desea usar este evento (aquí se debe reemplazar por una GUI)
                    fprintf('Evento no encontrado exactamente, pero existe uno cercano: %s\n', catalogo{filasCoincidencia,1});
                    eleccion = input('¿Usar este evento? (s/n): ', 's');
                    if lower(eleccion) == 's'
                        datos_evento = catalogo(filasCoincidencia, [8,9,10,16,17,18]);
                        evento_encontrado = sprintf('Lat.: %.2f Long.: %.2f Prof.: %.0f Magn.: %.1f %s Fuente: %s', ...
                            datos_evento{1,1}, datos_evento{1,2}, datos_evento{1,3}, datos_evento{1,4}, datos_evento{1,5}{1}, datos_evento{1,6}{1});
                    else
                        evento_encontrado ='Evento no ubicado';
                    end
                else
                    evento_encontrado = 'Evento no ubicado';
                end
            end
            % busqueda sumando 5 horas
            if contains(evento_encontrado, 'Evento no ubicado')
                %Probar sumando 5 horas
                % Convertir a un objeto datetime
                fecha_dt = datetime(fechahorabuscar, 'InputFormat', 'yyyyMMddHHmmss', 'Format', 'yyyyMMddHHmm00');
                % Sumar 5 horas
                fecha_dt = fecha_dt + hours(5);
                % Convertir nuevamente al formato requerido
                fechahoramas5 = datestr(fecha_dt, 'yyyymmddHHMM00');
                % Buscar el índice en el catálogo
                idx = find(strcmp(catalogo{:,1}, fechahoramas5));
            
                if ~isempty(idx)
                    % Extraer datos del catálogo
                    datos_evento = catalogo(idx, [8,9,10,16,17,18]);
                    evento_encontrado = sprintf('Lat.: %.2f Long.: %.2f Prof.: %.0f Magn.: %.1f %s Fuente: %s', ...
                        datos_evento{1,1}, datos_evento{1,2}, datos_evento{1,3}, datos_evento{1,4}, datos_evento{1,5}{1}, datos_evento{1,6}{1});
                else
                    %busco en un rango + - 3minutos
                    % Convertir a un objeto datetime
                    fecha_dt = datetime(fechahoramas5, 'InputFormat', 'yyyyMMddHHmmss', 'Format', 'yyyyMMddHHmm00');
                    % Sumar 3 minutos
                    fechalimiteSuperior = fecha_dt + minutes(3);
                    % Restar 3 minutos
                    fechalimiteInferior = fecha_dt - minutes(3);

                    % Convertir nuevamente al formato requerido
                    formlimiteSuperior = datestr(fechalimiteSuperior, 'yyyymmddHHMM00');
                    formlimiteInferior = datestr(fechalimiteInferior, 'yyyymmddHHMM00');

                    % Calcular los límites de búsqueda (±3 minutos)
                    limiteInferior = str2double(formlimiteInferior); % 3 minutos antes
                    limiteSuperior = str2double(formlimiteSuperior); % 3 minutos después

                    % Cargar primera columna de la tabla del catálogo
                    columnaFechas = catalogo{:, 1}; % Extraer la primera columna (suponiendo que es numérica)

                    filasCoincidencia = find(columnaFechas >= limiteInferior & columnaFechas <= limiteSuperior);

                    % Mostrar los resultados
                    if ~isempty(filasCoincidencia)
                        disp('Se encontraron los siguientes eventos en el rango de ±3 minutos:');
                        disp(catalogo(filasCoincidencia, :)); % Muestra las filas completas de la tabla
                        % Preguntar si desea usar este evento (aquí se debe reemplazar por una GUI)
                        fprintf('Evento no encontrado exactamente, pero existe uno cercano: %s\n', catalogo{filasCoincidencia,1});
                        eleccion = input('¿Usar este evento? (s/n): ', 's');
                        if lower(eleccion) == 's'
                            datos_evento = catalogo(filasCoincidencia, [8,9,10,16,17,18]);
                            evento_encontrado = sprintf('Lat.: %.2f Long.: %.2f Prof.: %.0f Magn.: %.1f %s Fuente: %s', ...
                                datos_evento{1,1}, datos_evento{1,2}, datos_evento{1,3}, datos_evento{1,4}, datos_evento{1,5}{1}, datos_evento{1,6}{1});
                        else
                            evento_encontrado ='Evento no ubicado';
                        end
                    else
                        evento_encontrado = 'Evento no ubicado';
                    end
                end
            end
            %VERIFICAR A QUE ESTACIÓN CORRESPONDE

            fila_coincidenciaest = find(strcmp(datos_excel.direstacion, direstacion) & ...
                         strcmp(datos_excel.serialNumber, serialNumber) & ...
                         strcmp(datos_excel.model, model) & ...
                         strcmp(datos_excel.stationID, stationID) & ...
                         strcmp(datos_excel.comment, comment));

            % Verificar si se encontró una coincidencia
            if ~isempty(fila_coincidenciaest)
                estacion = datos_excel{fila_coincidenciaest, 6}; % Obtener el valor de la sexta columna
                fprintf('Estación encontrada: %s\n', estacion{1});
            else
                fprintf('No se encontró una coincidencia en la tabla.\n');
                estacion="no valida"
            end


            %PREPARO INFORMACIÓN PARA GUARDAR
            % Guardo datos en una matriz
            datosRegistro = {fechaDesdeNombre, fechaCreacionStr, eventoIndex, direstacion, serialNumber, model, ...
                 stationID, comment, eventStartTime, triggerTimer, NMS, ...
                 nomcanal1, nomcanal2, nomcanal3, tiposensor, ...
                 GainC1, GainC2, GainC3, fullscC1, fullscC2, fullscC3, ...
                 SensitiC1, SensitiC2, SensitiC3, DampC1, DampC2, DampC3, ...
                 NatFreqC1, NatFreqC2, NatFreqC3, evento_encontrado};
            registroEventos = [registroEventos; datosRegistro];
            
            %ELIMINO ARCHIVOS GENERADOS
            %Borro archivos temporales
            hdrFile = strrep(archivo_evt, '.EVT', '.HDR');
            shdfile = strrep(archivo_evt, '.EVT', '.SHD');
            CC1file = strrep(archivo_evt, '.EVT', '.001');
            CC2file = strrep(archivo_evt, '.EVT', '.002');
            CC3file = strrep(archivo_evt, '.EVT', '.003');
            command = ['Del ' hdrFile];
            status1= system(command);
            command = ['Del ' shdfile];
            status2 = system(command);
            command = ['Del ' CC1file];
            status3 = system(command);
            command = ['Del ' CC2file];
            status4 = system(command);
            command = ['Del ' CC3file];
            status5 = system(command);

        end
    end
end

% Escribir la matriz completa en Excel
writecell(registroEventos, archivoExcel, 'Sheet', 'Eventos', 'Range', ['A' num2str(ultimaFila)]);

% Mostrar resumen
fprintf('Eventos procesados: %d\n', size(eventos_procesados, 1));
fprintf('Eventos no ubicados: %d\n', size(eventos_no_ubicados, 1));
end